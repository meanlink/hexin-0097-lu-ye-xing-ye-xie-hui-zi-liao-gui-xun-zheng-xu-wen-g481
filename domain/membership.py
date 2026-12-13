"""Member credentials and current chapter grant with an optimistic revision."""
from hashlib import pbkdf2_hmac
from hmac import compare_digest
from secrets import token_hex
from time import time

from domain.documents import int_field, str_field
from runtime.errors import BusinessError

MAX_GRANT_SECONDS = 60 * 86400


def clock():
    return int(time())


def make_verifier(secret, salt):
    return pbkdf2_hmac("sha256", secret.encode(), bytes.fromhex(salt), 80_000).hex()


def register(conn, body, role=None):
    member = str_field(body, "member")
    key = str_field(body, "reader_key", 200)
    if len(key) < 16 or not key.isascii():
        raise BusinessError("Reader key must use at least 16 ASCII characters", 400)
    salt = token_hex(12)
    conn.execute("INSERT INTO reader_accounts(member,verifier) VALUES(?,?)",
                 (member, salt + ":" + make_verifier(key, salt)))
    return {"member": member}


def check_identity(conn, body):
    member = str_field(body, "member")
    key = str_field(body, "reader_key", 200)
    actor = conn.execute("SELECT * FROM reader_accounts WHERE member=?", (member,)).fetchone()
    salt, hashed = actor["verifier"].split(":") if actor else ("11" * 12, "0" * 64)
    matches = compare_digest(make_verifier(key, salt), hashed)
    if not (matches and actor and not actor["disabled"]):
        raise BusinessError("Reader credential not accepted", 403, code="reader_denied")
    return member


def record(conn, member, cabinet):
    return conn.execute("SELECT * FROM cabinet_grants WHERE member=? AND cabinet=?", (member,cabinet)).fetchone()


def authorize(conn, member, cabinet, now):
    grant = record(conn, member, cabinet)
    if not grant or grant["closed"] or not grant["start"] <= now < grant["expiry"]:
        raise BusinessError("Cabinet grant is no longer available", 403, code="cabinet_denied")
    return grant


def grant(conn, body, role=None):
    member, cabinet = str_field(body, "member"), str_field(body, "cabinet")
    if not conn.execute("SELECT 1 FROM reader_accounts WHERE member=? AND disabled=0", (member,)).fetchone():
        raise BusinessError("Reader is disabled or unknown", 404)
    if not conn.execute("SELECT 1 FROM cabinets WHERE cabinet=?", (cabinet,)).fetchone():
        raise BusinessError("Cabinet is unknown", 404)
    old = record(conn, member, cabinet)
    expected = int_field(body, "expected", 0)
    if expected != (old["revision"] if old else 0):
        raise BusinessError("Cabinet grant revision changed")
    begin, end = int_field(body, "start"), int_field(body, "expiry")
    if begin >= end or end - begin > MAX_GRANT_SECONDS:
        raise BusinessError("Cabinet grant must last between one second and sixty days", 400)
    if old and begin < old["start"]:
        raise BusinessError("Grant change cannot roll back the member timeline")
    conn.execute(
        "INSERT INTO cabinet_grants VALUES(?,?,?,?,?,0) ON CONFLICT(member,cabinet) DO UPDATE SET "
        "revision=excluded.revision,start=excluded.start,expiry=excluded.expiry,closed=0",
        (member, cabinet, expected+1, begin, end)
    )
    log_grant(conn, member, cabinet, expected + 1, "grant", begin)
    return {"member": member, "cabinet": cabinet, "revision": expected+1, "expiry": end}


def revoke(conn, body, role=None):
    member, cabinet = str_field(body, "member"), str_field(body, "cabinet")
    old = record(conn, member, cabinet)
    if not old or old["revision"] != int_field(body, "expected"):
        raise BusinessError("Cabinet grant revision changed")
    conn.execute("UPDATE cabinet_grants SET closed=1,revision=revision+1 WHERE member=? AND cabinet=?",
                 (member, cabinet))
    log_grant(conn, member, cabinet, old["revision"] + 1, "revoke", clock())
    return {"member": member, "cabinet": cabinet, "closed": True, "revision": old["revision"]+1}


def disable(conn, body, role=None):
    member = str_field(body, "member")
    count = conn.execute("UPDATE reader_accounts SET disabled=1 WHERE member=?", (member,)).rowcount
    if not count:
        raise BusinessError("Reader is unknown", 404)
    bump_grants(conn, member, "disable", closed=True)
    return {"member": member, "disabled": True}


def active_cabinets(conn, body, role=None):
    member = check_identity(conn, body)
    now = clock()
    result = conn.execute(
        "SELECT g.cabinet,g.revision,g.expiry,c.label FROM cabinet_grants g JOIN cabinets c USING(cabinet) "
        "WHERE member=? AND closed=0 AND start<=? AND expiry>? ORDER BY cabinet",
        (member, now, now)
    )
    return {"member": member, "accessible": [dict(row) for row in result]}


def log_grant(conn, member, cabinet, revision, action, effective):
    conn.execute("INSERT INTO grant_audit VALUES(?,?,?,?,?,?)",
                 (member, cabinet, revision, action, effective, clock()))


def bump_grants(conn, member, action, *, closed):
    now = clock()
    active = conn.execute(
        "SELECT cabinet,revision FROM cabinet_grants WHERE member=? AND closed=0", (member,)
    ).fetchall()
    for item in active:
        conn.execute(
            "UPDATE cabinet_grants SET revision=revision+1,closed=? WHERE member=? AND cabinet=?",
            (closed, member, item["cabinet"])
        )
        log_grant(conn, member, item["cabinet"], item["revision"]+1, action, now)
    return len(active)


def rotate_key(conn, body, role=None):
    member = check_identity(conn, body)
    key = str_field(body, "new_key", 200)
    if len(key) < 16 or not key.isascii() or key == str_field(body, "reader_key", 200):
        raise BusinessError("Replacement key must differ and use at least 16 ASCII characters", 400)
    salt = token_hex(12)
    conn.execute("UPDATE reader_accounts SET verifier=? WHERE member=?", (salt + ":" + make_verifier(key, salt), member))
    return {"member": member, "grants_revised": bump_grants(conn, member, "rotate", closed=False)}


def review_grant(conn, body, role=None):
    member, cabinet = str_field(body, "member"), str_field(body, "cabinet")
    latest = record(conn, member, cabinet)
    if latest is None:
        raise BusinessError("Grant is unknown", 404)
    rows = conn.execute(
        "SELECT revision,action,effective_at,recorded_at FROM grant_audit "
        "WHERE member=? AND cabinet=? ORDER BY revision", (member, cabinet)
    )
    return {"grant": dict(latest), "changes": [dict(row) for row in rows]}
