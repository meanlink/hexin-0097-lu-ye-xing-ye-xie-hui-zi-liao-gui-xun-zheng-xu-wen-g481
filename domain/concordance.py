"""Index only approved minute editions and score authorized page paragraphs."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import log
import re
from unicodedata import normalize

from domain import documents
from runtime.errors import BusinessError

WORD = re.compile(r"[a-z0-9]+|[\u3400-\u9fff]+", re.IGNORECASE)
NOISE = {"the", "and", "for", "with", "was", "are", "did", "when", "what", "how", "is", "it", "we",
         "can", "of", "then", "there", "they", "this", "that", "about", "does", "do", "a", "an", "on", "in"}


@dataclass(frozen=True)
class Hit:
    minute: str
    revision: int
    page: int
    parcel: int
    text: str
    score: float
    terms: tuple[str, ...]


def tokens(value):
    words = []
    for mark in WORD.findall(normalize("NFKC", value).casefold()):
        if "\u3400" <= mark[0] <= "\u9fff" and len(mark) > 1:
            words.extend(mark[pos:pos+2] for pos in range(len(mark)-1))
        elif mark not in NOISE:
            words.append(mark)
    return words


def publish(conn, body, role=None):
    code = documents.str_field(body, "minute")
    digest = documents.str_field(body, "digest", 64)
    revision = documents.int_field(body, "revision")
    expected = documents.int_field(body, "expected", 0)
    active = documents.replace_head(conn, code, revision, expected, digest, documents.int_field(body, "now"))
    pages = conn.execute(
        "SELECT page,parcel,body FROM paragraphs WHERE minute=? AND revision=? ORDER BY page,parcel",
        (code, revision)
    )
    count = 0
    for item in pages:
        terms = Counter(tokens(item["body"]))
        count += len(terms)
        conn.executemany("INSERT INTO concordance VALUES(?,?,?,?,?,?)",
                         [(term, code, revision, item["page"], item["parcel"], freq) for term, freq in terms.items()])
    if not count:
        # Dispatch rolls the head change back with the unindexable edition.
        raise BusinessError("Approved edition needs indexable meeting text")
    return {"minute": code, "revision": revision, "digest": active["digest"], "indexed_terms": count}


def search(conn, cabinet, query, *, anchors=(), limit=3):
    origin = expanded_query(conn, cabinet, tuple(dict.fromkeys(tokens(query)))[:24])
    extras = tuple(word for word in dict.fromkeys(anchors) if word not in origin)[:12]
    terms = (*origin, *extras)
    if not terms:
        return []
    placeholders = ",".join("?" for _ in terms)
    rows = conn.execute(
        "SELECT c.*,p.body FROM concordance c JOIN minutes m ON m.minute=c.minute AND m.head=c.revision "
        "JOIN paragraphs p USING(minute,revision,page,parcel) "
        f"WHERE m.cabinet=? AND m.withdrawn=0 AND c.term IN ({placeholders})",
        (cabinet, *terms)
    ).fetchall()
    population = conn.execute(
        "SELECT count(*) FROM paragraphs p JOIN minutes m ON m.minute=p.minute AND m.head=p.revision "
        "WHERE m.cabinet=? AND m.withdrawn=0", (cabinet,)
    ).fetchone()[0]
    document_frequency = Counter(row["term"] for row in rows)
    by_paragraph = defaultdict(list)
    for row in rows:
        by_paragraph[(row["minute"], row["revision"], row["page"], row["parcel"])].append(row)
    scores = []
    for identity, posting in by_paragraph.items():
        body = posting[0]["body"]
        length = len(tokens(body))
        matched = tuple(sorted(row["term"] for row in posting))
        if origin and not (set(origin) & set(matched)):
            continue
        score = sum(
            log(1 + (population - document_frequency[row["term"]] + .5) /
                (document_frequency[row["term"]] + .5))
            * (row["frequency"] * 2.2 / (row["frequency"] + 1.2 * (.4 + .6 * length / 30)))
            * (1.0 if row["term"] in origin else .35)
            for row in posting
        )
        scores.append(Hit(*identity, body, score, matched))
    return sorted(scores, key=lambda item: (-item.score, item.minute, item.page, item.parcel))[:limit]


def explain_index(conn, body, role=None):
    cabinet = documents.str_field(body, "cabinet")
    result = conn.execute(
        "SELECT m.minute,m.head,count(c.term) AS postings,count(DISTINCT c.term) AS terms "
        "FROM minutes m LEFT JOIN concordance c ON c.minute=m.minute AND c.revision=m.head "
        "WHERE m.cabinet=? AND m.head>0 AND m.withdrawn=0 GROUP BY m.minute ORDER BY m.minute",
        (cabinet,)
    )
    return {"cabinet": cabinet, "inventory": [dict(row) for row in result]}


def set_expansion(conn, body, role=None):
    cabinet = documents.str_field(body, "cabinet")
    spelling = tokens(documents.str_field(body, "spelling", 36))
    expansion = tokens(documents.str_field(body, "expansion", 72))
    expected = documents.int_field(body, "expected", 0)
    if len(spelling) != 1 or not 1 <= len(expansion) <= 5 or spelling[0] in expansion:
        raise BusinessError("Glossary requires a single short form and a different expansion", 400)
    incumbent = conn.execute("SELECT revision FROM cabinet_glossary WHERE cabinet=? AND spelling=?",
                             (cabinet, spelling[0])).fetchone()
    if expected != (incumbent["revision"] if incumbent else 0):
        raise BusinessError("Glossary revision changed")
    conn.execute(
        "INSERT INTO cabinet_glossary VALUES(?,?,?,?,0) ON CONFLICT(cabinet,spelling) DO UPDATE SET "
        "expansion=excluded.expansion,revision=excluded.revision,retired=0",
        (cabinet, spelling[0], " ".join(expansion), expected+1)
    )
    return {"cabinet": cabinet, "spelling": spelling[0], "revision": expected + 1, "terms": expansion}


def retire_expansion(conn, body, role=None):
    cabinet = documents.str_field(body, "cabinet")
    spelling = tokens(documents.str_field(body, "spelling", 36))
    expected = documents.int_field(body, "expected")
    if len(spelling) != 1:
        raise BusinessError("Unknown glossary short form", 404)
    changed = conn.execute(
        "UPDATE cabinet_glossary SET revision=revision+1,retired=1 "
        "WHERE cabinet=? AND spelling=? AND revision=? AND retired=0",
        (cabinet, spelling[0], expected)
    ).rowcount
    if changed != 1:
        raise BusinessError("Glossary change no longer matches a live short form")
    return {"cabinet": cabinet, "spelling": spelling[0], "revision": expected + 1, "retired": True}


def expanded_query(conn, cabinet, origin):
    expansions = {
        row["spelling"]: row["expansion"].split() for row in conn.execute(
            "SELECT spelling,expansion FROM cabinet_glossary WHERE cabinet=? AND retired=0", (cabinet,)
        )
    }
    return tuple(dict.fromkeys(word for term in origin for word in (term, *expansions.get(term, ()))))[:36]
