from domain import citations, dialogue, documents, membership, seed
from runtime.errors import BusinessError
from tests.fixture import CabinetCase


class CitationTests(CabinetCase):
    def setUp(self):
        super().setUp()
        self.session = {**self.credentials, "cabinet": self.north, "session": "PRIMER"}
        dialogue.start(self.conn, self.session)
        answer = dialogue.synthesize(self.conn, {**self.session, "question": "gauge brass", "turn": 1})
        self.reference = {**self.credentials, "reference": answer["citations"][0]["reference"]}

    def test_reference_returns_exact_page_content(self):
        detail = citations.open_reference(self.conn, self.reference)
        self.assertEqual((detail["minute"], detail["revision"], detail["page"], detail["parcel"]), (self.minute, 1, 5, 2))
        self.assertIn(detail["excerpt"], detail["section"])

    def test_credential_rotation_cannot_expose_someone_elses_link(self):
        membership.register(self.conn, {**self.credentials, "member": "Bela"})
        membership.grant(self.conn, {"member": "Bela", "cabinet": self.north, "expected": 0,
                                     "start": seed.NOW, "expiry": seed.NOW + 900})
        with self.assertRaises(BusinessError) as error:
            citations.open_reference(self.conn, {**self.reference, "member": "Bela"})
        self.assertEqual(error.exception.status, 404)

    def test_withdrawn_document_cannot_resolve_immutable_page(self):
        documents.withdraw(self.conn, {"minute": self.minute, "expected": 1})
        with self.assertRaisesRegex(BusinessError, "withdrawn"):
            citations.open_reference(self.conn, self.reference)
        self.assertEqual(citations.activity(self.conn, self.session)["active"], [])

    def test_revoked_cabinet_gets_denial_even_if_reference_is_recent(self):
        membership.revoke(self.conn, {"member": self.credentials["member"], "cabinet": self.north, "expected": 1})
        with self.assertRaises(BusinessError) as error:
            citations.open_reference(self.conn, self.reference)
        self.assertEqual(error.exception.code, "cabinet_denied")

    def test_live_activity_only_includes_current_grant_and_revision(self):
        self.assertEqual(citations.activity(self.conn, self.session)["active"][0]["citations"], 1)
        seed.edition(self.conn, self.minute, "New gauge bearing instructions", 1)
        self.assertEqual(citations.activity(self.conn, self.session)["active"], [])

    def test_excerpt_prefers_relevant_sentence_over_earlier_one(self):
        self.assertEqual(citations.excerpt("Meeting opened at noon. Clamp the gauge with brass.", ("clamp", "brass")),
                         "Clamp the gauge with brass.")

    def test_expired_session_does_not_resolve_citation_by_client_backdating(self):
        self.clock.return_value = seed.NOW + 3600
        with self.assertRaises(BusinessError):
            citations.open_reference(self.conn, {**self.reference, "now": seed.NOW})

    def test_bookmark_hides_pointer_detail_after_replacement(self):
        entry = {**self.reference, "name": "Old measurements"}
        citations.bookmark(self.conn, entry)
        active = citations.bookmark_list(self.conn, self.session)["bookmarks"]
        self.assertEqual(active[0]["page"], 5)
        seed.edition(self.conn, self.minute, "Checked gauge plates are stored in a sealed cupboard.", 1)
        expired = citations.bookmark_list(self.conn, self.session)["bookmarks"]
        self.assertEqual(expired[0]["state"], "superseded")
        self.assertNotIn("page", expired[0])
        self.assertTrue(citations.drop_bookmark(self.conn, entry)["removed"])
        self.assertEqual(citations.bookmark_list(self.conn, self.session)["bookmarks"], [])
