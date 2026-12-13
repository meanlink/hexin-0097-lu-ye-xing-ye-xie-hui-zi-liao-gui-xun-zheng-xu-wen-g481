"""Cabinet-confined follow-ups that never replay invalidated text."""
from domain import citations, concordance, documents, membership
from runtime.errors import BusinessError

SESSION_LIFETIME = 3600


def start(conn, body, role=None):
    member = membership.check_identity(conn, body)
    cabinet = documents.str_field(body, "cabinet")
    session = documents.str_field(body, "session")
    now = membership.clock()
    grant = membership.authorize(conn, member, cabinet, now)
    expires = min(grant["expiry"], now + SESSION_LIFETIME)
    conn.execute(
        "INSERT INTO sessions(session,member,cabinet,grant_revision,expires) VALUES(?,?,?,?,?)",
        (session, member, cabinet, grant["revision"], expires),
    )
    return {"session": session, "cabinet": cabinet, "grant_revision": grant["revision"], "expires": expires}


def load_session(conn, body):
    member = membership.check_identity(conn, body)
    code = documents.str_field(body, "session")
    now = membership.clock()
    row = conn.execute("SELECT * FROM sessions WHERE session=? AND member=?", (code, member)).fetchone()
    if not row:
        raise BusinessError("Session is not visible to this reader", 404)
    cabinet = body.get("cabinet", row["cabinet"])
    if cabinet != row["cabinet"]:
        raise BusinessError("Session cannot cross chapter cabinets", 403, code="chapter_changed")
    grant = membership.authorize(conn, member, row["cabinet"], now)
    if now >= row["expires"] or grant["revision"] != row["grant_revision"]:
        raise BusinessError("Session must reopen using new permissions", code="session_stale")
    return row, now


def synthesize(conn, body, role=None):
    session, now = load_session(conn, body)
    question = documents.str_field(body, "question", 420)
    turn = documents.int_field(body, "turn", 1, 64)
    if turn != session["next_turn"]:
        raise BusinessError("Turn must be the next turn in this cabinet session", code="turn_changed")
    followup = body.get("followup", False)
    if type(followup) is not bool:
        raise BusinessError("Follow-up flag must be boolean", 400)
    previous = last_turn(conn, session["session"], turn)
    if previous and previous["issued"] > now:
        raise BusinessError("Server clock drift placed this turn before its parent")
    anchors = ()
    if followup:
        if turn == 1:
            raise BusinessError("First turn cannot use unbound context", 400)
        if turn <= context_floor(conn, session["session"]):
            raise BusinessError("Topic reset requires a question with its own context", 400)
        anchors = citations.live_anchors(conn, session["session"], turn-1)
    hits = concordance.search(conn, session["cabinet"], question, anchors=anchors) if (not followup or anchors) else []
    if hits:
        reason = "cited"
    elif followup and not anchors:
        reason = "no_current_context"
    else:
        reason = "clarify_topic"
    conn.execute("INSERT INTO turns VALUES(?,?,?,?,?)", (session["session"], turn, question, now, reason))
    evidence = citations.persist(conn, session["session"], turn, hits)
    conn.execute("UPDATE sessions SET next_turn=next_turn+1 WHERE session=?", (session["session"],))
    return {"session": session["session"], "cabinet": session["cabinet"], "turn": turn,
            "grant_revision": session["grant_revision"], "status": reason, "answer": citations.render(evidence),
            "citations": evidence}


def timeline(conn, body, role=None):
    row, now = load_session(conn, body)
    items = conn.execute(
        "SELECT t.turn,t.issued,COUNT(r.reference) AS references_total,"
        "SUM(CASE WHEN m.withdrawn=0 AND m.head=r.revision THEN 1 ELSE 0 END) AS references_current "
        "FROM turns t LEFT JOIN references_issued r USING(session,turn) LEFT JOIN minutes m USING(minute) "
        "WHERE t.session=? AND t.issued<=? GROUP BY t.turn ORDER BY t.turn", (row["session"], now)
    )
    return {"session": row["session"], "next_turn": row["next_turn"],
            "topic_starts_at": context_floor(conn, row["session"]),
            "timeline": [dict(item) for item in items]}


def close(conn, body, role=None):
    row, now = load_session(conn, body)
    conn.execute("UPDATE sessions SET expires=? WHERE session=?", (now, row["session"]))
    return {"session": row["session"], "closed": True, "at": now}


def last_turn(conn, session, next_turn):
    return conn.execute(
        "SELECT issued FROM turns WHERE session=? AND turn=?", (session, next_turn-1)
    ).fetchone()


def context_floor(conn, session):
    return conn.execute("SELECT coalesce(max(first_turn),1) FROM consultation_resets WHERE session=?",
                        (session,)).fetchone()[0]


def reset_context(conn, body, role=None):
    session, now = load_session(conn, body)
    turn = documents.int_field(body, "expected_turn", 1, 64)
    if turn != session["next_turn"] or turn == 1:
        raise BusinessError("Refresh conversation before starting a new topic")
    previous = last_turn(conn, session["session"], turn)
    if now < previous["issued"]:
        raise BusinessError("Topic reset cannot precede the last question")
    conn.execute("INSERT INTO consultation_resets VALUES(?,?,?) ON CONFLICT(session,first_turn) DO NOTHING",
                 (session["session"], turn, now))
    return {"session": session["session"], "topic_starts_at": turn, "grant_revision": session["grant_revision"]}


def list_active(conn, body, role=None):
    member = membership.check_identity(conn, body)
    cabinet = documents.str_field(body, "cabinet")
    now = membership.clock()
    grant = membership.authorize(conn, member, cabinet, now)
    rows = conn.execute(
        "SELECT s.session,s.expires,s.next_turn,coalesce(max(r.first_turn),1) AS topic_from "
        "FROM sessions s LEFT JOIN consultation_resets r USING(session) "
        "WHERE member=? AND cabinet=? AND grant_revision=? AND expires>? GROUP BY s.session "
        "ORDER BY expires,session", (member, cabinet, grant["revision"], now)
    )
    return {"cabinet": cabinet, "sessions": [dict(row) for row in rows]}
