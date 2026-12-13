"""Role table for the meeting-minute desk."""
from domain import citations, concordance, dialogue, documents, membership

OPEN = ("admin", "operator", "viewer")
STAFF = ("admin", "operator")
ADMIN = ("admin",)
OPERATIONS = {
    "register-cabinet": (documents.register_cabinet, ADMIN),
    "register-minute": (documents.record_minute, STAFF),
    "deposit-edition": (documents.deposit, STAFF),
    "publish-edition": (concordance.publish, ADMIN),
    "withdraw-minute": (documents.withdraw, ADMIN),
    "cabinet-inventory": (documents.cabinet_inventory, STAFF),
    "set-cabinet-expansion": (concordance.set_expansion, STAFF),
    "retire-cabinet-expansion": (concordance.retire_expansion, STAFF),
    "postings-inventory": (concordance.explain_index, STAFF),
    "enroll-reader": (membership.register, ADMIN),
    "grant-cabinet": (membership.grant, ADMIN),
    "revoke-cabinet": (membership.revoke, ADMIN),
    "disable-reader": (membership.disable, ADMIN),
    "rotate-reader-key": (membership.rotate_key, OPEN),
    "review-grant": (membership.review_grant, ADMIN),
    "reader-cabinets": (membership.active_cabinets, OPEN),
    "start-consultation": (dialogue.start, OPEN),
    "ask-cabinet": (dialogue.synthesize, OPEN),
    "consultation-timeline": (dialogue.timeline, OPEN),
    "close-consultation": (dialogue.close, OPEN),
    "reset-consultation-topic": (dialogue.reset_context, OPEN),
    "current-consultations": (dialogue.list_active, OPEN),
    "bookmark-reference": (citations.bookmark, OPEN),
    "reader-bookmarks": (citations.bookmark_list, OPEN),
    "drop-bookmark": (citations.drop_bookmark, OPEN),
    "read-reference": (citations.open_reference, OPEN),
    "current-reference-summary": (citations.activity, OPEN),
}
NO_REPLAY = {name for name, (_, roles) in OPERATIONS.items() if roles == OPEN}
