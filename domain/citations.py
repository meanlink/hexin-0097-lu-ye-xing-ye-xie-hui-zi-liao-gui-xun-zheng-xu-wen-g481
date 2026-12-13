"""Issue page anchors from live editions and revalidate them on readback."""
from hashlib import sha256
import re

from domain import documents, membership
from runtime.errors import BusinessError


def excerpt(text, terms):
    from domain.concordance import tokens

    sentences = [piece.strip() for piece in re.split(r"(?<=[.!?。！？])\s+|\n+", text) if piece.strip()]
    best = max(sentences, key=lambda sentence: (len(set(tokens(sentence)) & set(terms)), -len(sentence)))
    return best[:300].rstrip() + ("…" if len(best) > 300 else "")


def persist(conn, session, turn, hits):
    output = []
    for hit in hits:
        text = excerpt(hit.text, hit.terms)
        content = (session, turn, hit.minute, hit.revision, hit.page, hit.parcel)
        digest = sha256(repr(content).encode()).hexdigest()
        conn.execute("INSERT INTO references_issued VALUES(?,?,?,?,?,?,?,?)", (digest, *content, text))
        output.append({"reference": digest, "minute": hit.minute, "revision": hit.revision,
                       "page": hit.page, "parcel": hit.parcel, "excerpt": text,
                       "score": round(hit.score, 6)})
    return output


def resolve_gate(conn, body):
    member = membership.check_identity(conn, body)
    code = documents.str_field(body, "reference", 64)
    now = membership.clock()
    row = conn.execute(
        "SELECT r.*,s.member,s.cabinet,s.grant_revision,s.expires,m.withdrawn,m.head,t.issued "
        "FROM references_issued r JOIN sessions s USING(session) "
        "JOIN turns t ON t.session=r.session AND t.turn=r.turn JOIN minutes m USING(minute) "
        "WHERE r.reference=? AND s.member=?", (code, member)
    ).fetchone()
    if row is None:
        raise BusinessError("Reference is not visible to this reader", 404, code="unknown_reference")
    grant = membership.authorize(conn, member, row["cabinet"], now)
    if not row["issued"] <= now < row["expires"] or grant["revision"] != row["grant_revision"]:
        raise BusinessError("Reference grant or session became stale", 409, code="stale_reference")
    if row["withdrawn"] or row["head"] != row["revision"]:
        raise BusinessError("Reference points to a withdrawn or superseded edition", 409, code="stale_reference")
    return row


def open_reference(conn, body, role=None):
    row = resolve_gate(conn, body)
    paragraph = conn.execute(
        "SELECT body FROM paragraphs WHERE minute=? AND revision=? AND page=? AND parcel=?",
        (row["minute"], row["revision"], row["page"], row["parcel"])
    ).fetchone()
    return {**{key: row[key] for key in ("reference", "minute", "revision", "page", "parcel", "excerpt")},
            "section": paragraph[0]}


def live_anchors(conn, session, turn):
    from domain.concordance import tokens

    refs = conn.execute(
        "SELECT r.excerpt,m.topic FROM references_issued r JOIN minutes m USING(minute) "
        "WHERE r.session=? AND r.turn=? AND m.head=r.revision AND m.withdrawn=0 "
        "ORDER BY r.minute,r.page,r.parcel", (session, turn)
    ).fetchall()
    return tuple(dict.fromkeys(term for row in refs for term in tokens(f"{row['topic']} {row['excerpt']}")))[:12]


def render(references):
    if not references:
        return "No current authorized paragraph supports this request."
    return " ".join(
        f"{entry['excerpt']} [{entry['minute']} rev {entry['revision']} p{entry['page']}.{entry['parcel']}]"
        for entry in references
    )


def activity(conn, body, role=None):
    member = membership.check_identity(conn, body)
    cabinet = documents.str_field(body, "cabinet")
    moment = membership.clock()
    grant = membership.authorize(conn, member, cabinet, moment)
    rows = conn.execute(
        "SELECT r.minute,r.revision,count(*) AS citations FROM references_issued r "
        "JOIN minutes m USING(minute) JOIN sessions s USING(session) "
        "WHERE m.withdrawn=0 AND m.head=r.revision AND s.cabinet=? AND s.member=? AND s.grant_revision=? "
        "AND s.expires>? GROUP BY r.minute,r.revision ORDER BY r.minute,r.revision",
        (cabinet, member, grant["revision"], moment)
    )
    return {"cabinet": cabinet, "grant_revision": grant["revision"], "active": [dict(row) for row in rows]}


def bookmark(conn, body, role=None):
    row = resolve_gate(conn, body)
    label = documents.str_field(body, "name", 70)
    at = membership.clock()
    conn.execute(
        "INSERT INTO reference_bookmarks VALUES(?,?,?) ON CONFLICT(reference,name) DO NOTHING",
        (row["reference"], label, at)
    )
    return {"reference": row["reference"], "name": label, "revision": row["revision"]}


def bookmark_list(conn, body, role=None):
    member = membership.check_identity(conn, body)
    cabinet = documents.str_field(body, "cabinet")
    at = membership.clock()
    grant = membership.authorize(conn, member, cabinet, at)
    names = [
        dict(row) for row in conn.execute(
            "SELECT b.name,b.noted,r.reference,r.minute,r.revision,r.page,r.parcel,"
            "CASE WHEN s.expires<=? THEN 'session_closed' WHEN m.withdrawn=1 THEN 'withdrawn' "
            "WHEN m.head<>r.revision THEN 'superseded' WHEN s.grant_revision<>? THEN 'grant_changed' "
            "ELSE 'current' END AS state "
            "FROM reference_bookmarks b JOIN references_issued r USING(reference) JOIN minutes m USING(minute) "
            "JOIN sessions s USING(session) WHERE s.member=? AND s.cabinet=? ORDER BY b.name,b.reference",
            (at, grant["revision"], member, cabinet)
        )
    ]
    for entry in names:
        if entry["state"] != "current":
            # Retain the reader's label so that the next visit can clean up dead bookmarks.
            for field in ("minute", "page", "parcel", "revision"):
                entry.pop(field)
    return {"cabinet": cabinet, "bookmarks": names}


def drop_bookmark(conn, body, role=None):
    reader = membership.check_identity(conn, body)
    ref = documents.str_field(body, "reference", 64)
    label = documents.str_field(body, "name", 70)
    removed = conn.execute(
        "DELETE FROM reference_bookmarks WHERE reference=? AND name=? AND EXISTS "
        "(SELECT 1 FROM references_issued r JOIN sessions s USING(session) "
        " WHERE r.reference=? AND s.member=?)", (ref, label, ref, reader)
    ).rowcount
    return {"removed": bool(removed)}
