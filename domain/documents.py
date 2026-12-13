"""Cabinets and page-numbered, immutable meeting-minute editions."""
from hashlib import sha256
import json
import unicodedata

from runtime.errors import BusinessError


def str_field(body, name, limit=100):
    value = body.get(name)
    if not isinstance(value, str):
        raise BusinessError(f"{name} requires text", 400)
    value = unicodedata.normalize("NFKC", value).strip()
    if not value or len(value) > limit or any(ch in value for ch in "\r\x00"):
        raise BusinessError(f"{name} is empty, too long or contains a control character", 400)
    return value


def int_field(body, name, lower=1, upper=4_102_444_800):
    value = body.get(name)
    if type(value) is not int or not lower <= value <= upper:
        raise BusinessError(f"{name} is out of range", 400)
    return value


def register_cabinet(conn, body, role=None):
    cabinet = str_field(body, "cabinet")
    chapter = str_field(body, "chapter")
    label = str_field(body, "label", 250)
    conn.execute("INSERT INTO cabinets VALUES(?,?,?)", (cabinet, chapter, label))
    return {"cabinet": cabinet, "chapter": chapter, "label": label}


def record_minute(conn, body, role=None):
    cabinet = str_field(body, "cabinet")
    code = str_field(body, "minute")
    heading = str_field(body, "heading", 250)
    topic = str_field(body, "topic")
    if not conn.execute("SELECT 1 FROM cabinets WHERE cabinet=?", (cabinet,)).fetchone():
        raise BusinessError("Cabinet is not registered", 404)
    conn.execute("INSERT INTO minutes(minute,cabinet,heading,topic) VALUES(?,?,?,?)",
                 (code, cabinet, heading, topic))
    return {"minute": code, "cabinet": cabinet, "revision": 0, "heading": heading}


def current(conn, code):
    minute = conn.execute("SELECT * FROM minutes WHERE minute=?", (code,)).fetchone()
    if minute is None:
        raise BusinessError("Minute is not registered", 404)
    return minute


def parse_pages(body):
    items = body.get("paragraphs")
    if not isinstance(items, list) or not 1 <= len(items) <= 48:
        raise BusinessError("An edition needs 1 through 48 page paragraphs", 400)
    parsed = {}
    for entry in items:
        if not isinstance(entry, dict):
            raise BusinessError("Paragraph must contain page, parcel and body", 400)
        place = int_field(entry, "page", 1, 800), int_field(entry, "parcel", 1, 50)
        if place in parsed:
            raise BusinessError("Duplicate page and paragraph location", 400)
        parsed[place] = str_field(entry, "body", 2000)
    return [(page, parcel, value) for (page, parcel), value in sorted(parsed.items())]


def deposit(conn, body, role=None):
    code = str_field(body, "minute")
    minute = current(conn, code)
    if minute["withdrawn"]:
        raise BusinessError("Withdrawn minutes cannot receive editions")
    pages = parse_pages(body)
    issued = int_field(body, "issued")
    revision = conn.execute(
        "SELECT coalesce(max(revision),0)+1 FROM editions WHERE minute=?", (code,)
    ).fetchone()[0]
    digest = sha256(json.dumps(pages, ensure_ascii=False).encode()).hexdigest()
    conn.execute("INSERT INTO editions VALUES(?,?,?,?)", (code, revision, digest, issued))
    conn.executemany("INSERT INTO paragraphs VALUES(?,?,?,?,?)",
                     ((code, revision, *entry) for entry in pages))
    return {"minute": code, "revision": revision, "digest": digest, "paragraphs": len(pages)}


def replace_head(conn, code, revision, expected, digest, at):
    minute = current(conn, code)
    if minute["withdrawn"] or minute["head"] != expected or revision <= expected:
        raise BusinessError("Edition selection no longer matches the live minute")
    edition = conn.execute("SELECT * FROM editions WHERE minute=? AND revision=?", (code, revision)).fetchone()
    if not edition:
        raise BusinessError("Edition is not registered", 404)
    if edition["digest"] != digest or edition["issued"] > at:
        raise BusinessError("Edition digest or issuing time failed approval")
    conn.execute("UPDATE minutes SET head=? WHERE minute=?", (revision, code))
    return dict(edition)


def withdraw(conn, body, role=None):
    code = str_field(body, "minute")
    minute = current(conn, code)
    if minute["head"] != int_field(body, "expected", 0):
        raise BusinessError("Withdrawal arrived for a past head")
    conn.execute("UPDATE minutes SET withdrawn=1 WHERE minute=?", (code,))
    return {"minute": code, "withdrawn": True, "removed_revision": minute["head"]}


def cabinet_inventory(conn, body, role=None):
    cabinet = str_field(body, "cabinet")
    cursor = conn.execute(
        "SELECT m.minute,m.heading,m.head,m.withdrawn,count(e.revision) AS editions FROM minutes m "
        "LEFT JOIN editions e USING(minute) WHERE m.cabinet=? GROUP BY m.minute ORDER BY m.minute", (cabinet,)
    )
    return {"cabinet": cabinet, "minutes": [dict(row) for row in cursor]}
