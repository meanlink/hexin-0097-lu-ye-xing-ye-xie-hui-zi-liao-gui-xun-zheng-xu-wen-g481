from domain import dialogue, membership, seed
from runtime.errors import BusinessError
from tests.fixture import CabinetCase


class DialogueTests(CabinetCase):
    def setUp(self):
        super().setUp()
        self.dialog = {**self.credentials, "session": "T", "cabinet": self.north}
        dialogue.start(self.conn, self.dialog)
        self.ask = {**self.dialog, "turn": 1, "question": "wood gauge"}

    def test_unbound_followup_rejected(self):
        with self.assertRaisesRegex(BusinessError, "First turn"):
            dialogue.synthesize(self.conn, {**self.ask, "followup": True})
        self.assertEqual(dialogue.timeline(self.conn, self.dialog)["next_turn"], 1)

    def test_chapter_change_does_not_leak_restricted_terms(self):
        with self.assertRaisesRegex(BusinessError, "cross chapter"):
            dialogue.synthesize(self.conn, {**self.ask, "cabinet": self.south})
        self.assertEqual(dialogue.timeline(self.conn, self.dialog)["timeline"], [])

    def test_current_anchors_support_short_continuation(self):
        initial = dialogue.synthesize(self.conn, self.ask)
        related = dialogue.synthesize(self.conn, {**self.ask, "turn": 2, "question": "what about it", "followup": True})
        self.assertEqual(related["status"], "cited")
        self.assertEqual(related["citations"][0]["minute"], initial["citations"][0]["minute"])

    def test_superseded_anchors_do_not_enter_followup(self):
        dialogue.synthesize(self.conn, self.ask)
        seed.edition(self.conn, self.minute, "Calibrated gauges remain open to members.", 1)
        update = dialogue.synthesize(self.conn, {**self.ask, "turn": 2, "question": "what about it", "followup": True})
        self.assertEqual((update["status"], update["citations"]), ("no_current_context", []))
        stats = dialogue.timeline(self.conn, self.dialog)["timeline"]
        self.assertEqual((stats[0]["references_total"], stats[0]["references_current"]), (1, 0))

    def test_renewed_grant_never_revives_old_conversation(self):
        renewal = {"member": self.credentials["member"], "cabinet": self.north, "expected": 1,
                   "start": seed.NOW, "expiry": seed.NOW + 900}
        membership.grant(self.conn, renewal)
        with self.assertRaisesRegex(BusinessError, "new permissions"):
            dialogue.synthesize(self.conn, self.ask)
        new = dialogue.start(self.conn, {**self.dialog, "session": "NEW"})
        self.assertEqual(new["grant_revision"], 2)

    def test_closed_conversation_rejects_turns_and_history(self):
        dialogue.close(self.conn, self.dialog)
        with self.assertRaisesRegex(BusinessError, "must reopen"):
            dialogue.timeline(self.conn, self.dialog)

    def test_turn_retry_cannot_replay_prior_text(self):
        dialogue.synthesize(self.conn, self.ask)
        with self.assertRaisesRegex(BusinessError, "next turn"):
            dialogue.synthesize(self.conn, self.ask)

    def test_reset_context_requires_exact_turn_and_explicit_new_topic(self):
        dialogue.synthesize(self.conn, self.ask)
        with self.assertRaisesRegex(BusinessError, "Refresh"):
            dialogue.reset_context(self.conn, {**self.dialog, "expected_turn": 1})
        reset = dialogue.reset_context(self.conn, {**self.dialog, "expected_turn": 2})
        self.assertEqual(reset["topic_starts_at"], 2)
        self.assertEqual(dialogue.list_active(self.conn, self.dialog)["sessions"][0]["topic_from"], 2)
        with self.assertRaisesRegex(BusinessError, "own context"):
            dialogue.synthesize(self.conn, {**self.ask, "turn": 2, "followup": True})
        asked = dialogue.synthesize(self.conn, {**self.ask, "turn": 2, "question": "brass wedge"})
        self.assertEqual(asked["status"], "cited")
