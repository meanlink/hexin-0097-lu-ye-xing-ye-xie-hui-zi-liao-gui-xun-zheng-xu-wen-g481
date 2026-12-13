"""Two synthetic chapters with distinct minutes and a rotating approval."""
from domain import citations, concordance, dialogue, documents, membership

NOW = 2_010_000_000
ACCESS = {"member": "Ada", "reader_key": "north-cabinet-fixture-key-38"}
NORTH = "WOOD-SHOP"
SOUTH = "METAL-SHOP"
MINUTE = "WOOD-14"


def edition(conn, minute, text, expected=0, now=None):
    now = membership.clock() if now is None else now
    staged = documents.deposit(conn, {"minute": minute, "issued": now-150,
                                     "paragraphs": [{"page": 5, "parcel": 2, "body": text}]})
    return concordance.publish(conn, {**staged, "expected": expected, "now": now})


def seed(conn):
    if conn.execute("SELECT 1 FROM cabinets WHERE cabinet=?", (NORTH,)).fetchone():
        return {"cabinets": [NORTH, SOUTH]}
    now = membership.clock()
    fixtures = (
        (NORTH, "North member workshop", MINUTE, "wood gauge", "Clamp the hardwood gauge using two brass wedges. "
                                                           "Check the gauge clamp before measuring the finish."),
        (SOUTH, "South member workshop", "METAL-06", "metal gauge",
         "For the alloy gauge, use the steel vise and write the clamp ID in the restricted log."),
    )
    for cabinet, label, minute, topic, body in fixtures:
        documents.register_cabinet(conn, {"cabinet": cabinet, "chapter": cabinet + "-CHAPTER", "label": label})
        documents.record_minute(conn, {"cabinet": cabinet, "minute": minute, "heading": label + " debate", "topic": topic})
        edition(conn, minute, body, now=now)
    membership.register(conn, ACCESS)
    membership.grant(conn, {"member": ACCESS["member"], "cabinet": NORTH, "expected": 0,
                            "start": now-240, "expiry": now+3600})
    return {"cabinets": [NORTH, SOUTH]}


def demo(conn):
    request = {**ACCESS, "session": "NORTH-DESK", "cabinet": NORTH}
    dialogue.start(conn, request)
    before = dialogue.synthesize(conn, {**request, "turn": 1, "question": "wood gauge clamp"})
    evidence = citations.open_reference(conn, {**ACCESS, "reference": before["citations"][0]["reference"]})
    edition(conn, MINUTE, "Use the calibrated screw clamp and tag the new gauge before measuring the finish.", 1)
    fallback = dialogue.synthesize(conn, {**request, "turn": 2, "question": "is it still valid", "followup": True})
    refreshed = dialogue.synthesize(conn, {**request, "turn": 3, "question": "gauge calibrated"})
    return {"answer_before": before, "reference": evidence, "stale_context": fallback, "refreshed": refreshed}
