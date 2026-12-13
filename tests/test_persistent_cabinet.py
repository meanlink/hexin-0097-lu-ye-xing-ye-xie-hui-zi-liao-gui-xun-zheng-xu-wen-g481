from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from unittest.mock import patch

from app import seed as install
from domain import seed
from runtime.dispatch import invoke
from runtime.errors import BusinessError
from runtime.storage import connect


class PersistentCabinetTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / "minutes.sqlite3"
        self.time = self.enterContext(patch("domain.membership.clock", return_value=seed.NOW))
        self.boot = install(self.path)
        self.session = {**seed.ACCESS, "cabinet": seed.NORTH, "session": "WOOD-CONSULT-151"}
        self.ask = {**self.session, "turn": 1, "question": "brass gauge clamp"}

    def call(self, name, body, role="viewer", key=None):
        return invoke(name, body, role, path=self.path, request_key=key)

    def started(self):
        self.call("start-consultation", self.session)
        answer = self.call("ask-cabinet", self.ask)
        citation = answer["citations"][0]
        return {**seed.ACCESS, "reference": citation["reference"]}

    def test_restart_uses_persistent_session_and_the_same_paragraph(self):
        reference = self.started()
        conn = connect(self.path)
        self.addCleanup(conn.close)
        self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0], "wal")
        self.assertEqual(conn.execute("SELECT count(*) FROM sessions").fetchone()[0], 1)
        fresh = self.call("read-reference", reference)
        self.assertEqual(fresh["reference"], reference["reference"])
        self.assertEqual(fresh["minute"], seed.MINUTE)

    def test_withdrawal_denies_same_idempotency_key(self):
        reference = self.started()
        first = self.call("read-reference", reference, key="lookup-one")
        self.assertIn("hardwood", first["section"])
        self.call("withdraw-minute", {"minute": seed.MINUTE, "expected": 1}, "admin")
        with self.assertRaises(BusinessError) as stale:
            self.call("read-reference", reference, key="lookup-one")
        self.assertEqual(stale.exception.code, "stale_reference")

    def test_replay_of_turn_with_key_fails_after_permission_revision_changes(self):
        self.call("start-consultation", self.session)
        self.call("ask-cabinet", self.ask, key="question-one")
        self.call("revoke-cabinet", {"member": seed.ACCESS["member"], "cabinet": seed.NORTH,
                                   "expected": 1}, "admin")
        with self.assertRaises(BusinessError) as stale:
            self.call("ask-cabinet", self.ask, key="question-one")
        self.assertEqual(stale.exception.code, "cabinet_denied")

    def test_failed_publication_rolls_back_transition_and_preserves_search(self):
        stage = self.call("deposit-edition", {"minute": seed.MINUTE, "issued": seed.NOW, "paragraphs": [
            {"page": 1, "parcel": 1, "body": "!!! ? ? !"},
        ]}, "operator")
        with self.assertRaisesRegex(BusinessError, "indexable"):
            self.call("publish-edition", {**stage, "expected": 1, "now": seed.NOW}, "admin")
        current = self.call("cabinet-inventory", {"cabinet": seed.NORTH}, "operator")
        self.assertEqual(current["minutes"][0]["head"], 1)
        self.assertEqual(current["minutes"][0]["editions"], 2)
        ref = self.started()
        self.assertEqual(self.call("read-reference", ref)["revision"], 1)

    def test_public_operations_never_list_admin_only_index_metadata(self):
        with self.assertRaises(BusinessError) as denial:
            self.call("postings-inventory", {"cabinet": seed.SOUTH})
        self.assertEqual(denial.exception.status, 403)
        data = {"minute": seed.MINUTE, "issued": seed.NOW-1,
                "paragraphs": [{"page": 50, "parcel": 1, "body": "Technician field minutes"}]}
        stage = self.call("deposit-edition", data, "operator")
        with self.assertRaises(BusinessError) as denial:
            self.call("publish-edition", {**stage, "expected": 1, "now": seed.NOW}, "operator")
        self.assertEqual(denial.exception.status, 403)

    def test_conflicting_publish_requests_keep_one_live_revision(self):
        def deposit(body):
            return self.call("deposit-edition", {"minute": seed.MINUTE, "issued": seed.NOW-10,
                                                 "paragraphs": [{"page": 3, "parcel": 1, "body": body}]},
                             "operator")

        staged = [deposit("Use a screw clamp."), deposit("Use a tension clamp.")]

        def publish(item):
            try:
                record = self.call("publish-edition", {**item, "expected": 1, "now": seed.NOW}, "admin")
            except BusinessError:
                return None
            return record["revision"]

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(publish, staged))
        self.assertEqual(results.count(None), 1)
        head = next(item for item in results if item is not None)
        self.call("start-consultation", self.session)
        hit = self.call("ask-cabinet", self.ask)
        self.assertEqual(hit["citations"][0]["revision"], head)

    def test_idempotent_seed_cannot_restore_disabled_member(self):
        self.call("disable-reader", {"member": seed.ACCESS["member"]}, "admin")
        self.assertEqual(install(self.path), self.boot)
        with self.assertRaises(BusinessError) as err:
            self.call("reader-cabinets", seed.ACCESS)
        self.assertEqual(err.exception.code, "reader_denied")

    def test_key_rotation_changes_visible_sessions_across_processes(self):
        ref = self.started()
        updated = "desk-wood-rotated-key-3793"
        self.call("rotate-reader-key", {**seed.ACCESS, "new_key": updated})
        with self.assertRaises(BusinessError) as old:
            self.call("read-reference", ref)
        self.assertEqual(old.exception.code, "reader_denied")
        with self.assertRaises(BusinessError) as newer:
            self.call("read-reference", {**ref, "reader_key": updated})
        self.assertEqual(newer.exception.code, "stale_reference")
        fresh = self.call("start-consultation", {**self.session, "reader_key": updated, "session": "ROTATED"})
        self.assertEqual(fresh["grant_revision"], 2)

    def test_processing_a_pending_draft_never_surfaces_pages(self):
        data = {"minute": seed.MINUTE, "issued": seed.NOW,
                "paragraphs": [{"page": 8, "parcel": 5, "body": "Children’s framework safety working draft."}]}
        self.call("deposit-edition", data, "operator")
        self.call("start-consultation", self.session)
        result = self.call("ask-cabinet", {**self.ask, "question": "framework safety"})
        self.assertEqual(result["status"], "clarify_topic")
        self.assertEqual(result["citations"], [])
        self.assertEqual(self.call("consultation-timeline", self.session)["timeline"][0]["references_total"], 0)

    def test_batch_replacement_marks_saved_pointer_unavailable_without_removing_label(self):
        ref = self.started()
        self.call("bookmark-reference", {**ref, "name": "Desk pattern for Tuesday"})
        consent = {"cabinet": seed.NORTH, "member": seed.ACCESS["member"], "expected": 1,
                   "start": seed.NOW-1, "expiry": seed.NOW + 1800}
        self.call("grant-cabinet", consent, "admin")
        shelves = self.call("reader-bookmarks", {**seed.ACCESS, "cabinet": seed.NORTH})["bookmarks"]
        self.assertEqual(shelves[0]["state"], "grant_changed")
        self.assertEqual(shelves[0]["name"], "Desk pattern for Tuesday")
        self.assertNotIn("minute", shelves[0])

    def test_serialized_duplicate_questions_cannot_create_two_citation_sets(self):
        self.call("start-consultation", self.session)

        def submit(key):
            try:
                return self.call("ask-cabinet", self.ask, key=key)["status"]
            except BusinessError as err:
                return err.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            current = list(pool.map(submit, ["terminal-a", "terminal-b"]))
        self.assertEqual(sorted(current), ["cited", "turn_changed"])
        history = self.call("consultation-timeline", self.session)
        self.assertEqual(history["next_turn"], 2)
        self.assertEqual(sum(item["references_total"] for item in history["timeline"]), 1)
        self.assertEqual(history["timeline"][0]["references_current"], 1)
