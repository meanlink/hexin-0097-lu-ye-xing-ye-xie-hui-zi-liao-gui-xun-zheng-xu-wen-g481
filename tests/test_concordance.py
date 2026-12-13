from domain import concordance, documents, seed
from runtime.errors import BusinessError
from tests.fixture import CabinetCase


class ConcordanceTests(CabinetCase):
    def test_unicode_words_and_cjk_bigrams(self):
        self.assertEqual(concordance.tokens("Ｔｈｅ CLAMP 瓷窑标准"), ["clamp", "瓷窑", "窑标", "标准"])

    def test_publication_indexes_only_current_scoped_paragraphs(self):
        north = concordance.search(self.conn, self.north, "alloy gauge")
        south = concordance.search(self.conn, self.south, "alloy gauge")
        self.assertEqual([item.minute for item in north], [self.minute])
        self.assertEqual([item.minute for item in south], ["METAL-06"])
        self.assertNotIn("alloy", north[0].terms)

    def test_matching_parent_anchors_cannot_hide_unmatched_new_keyword(self):
        result = concordance.search(self.conn, self.north, "polymer", anchors=("clamp", "hardwood"))
        self.assertEqual(result, [])

    def test_replacement_keeps_old_posting_but_fails_live_retrieval(self):
        seed.edition(self.conn, self.minute, "Fitted micrometers replace the inspection tools.", expected=1)
        self.assertEqual(concordance.search(self.conn, self.north, "clamp"), [])
        found = concordance.search(self.conn, self.north, "inspection")
        self.assertEqual(found[0].revision, 2)
        old = self.conn.execute("SELECT count(*) FROM concordance WHERE minute=? AND revision=1", (self.minute,))
        self.assertGreater(old.fetchone()[0], 0)

    def test_stale_expected_head_preserves_old_index(self):
        stage = documents.deposit(self.conn, {"minute": self.minute, "issued": seed.NOW, "paragraphs": [
            {"page": 9, "parcel": 1, "body": "Support clamps and scrap liners are under review."},
        ]})
        with self.assertRaisesRegex(BusinessError, "selection"):
            concordance.publish(self.conn, {**stage, "expected": 0, "now": seed.NOW})
        self.assertEqual(concordance.explain_index(self.conn, {"cabinet": self.north})["inventory"][0]["head"], 1)

    def test_current_popularity_ignores_withdrawn_documents(self):
        documents.withdraw(self.conn, {"minute": self.minute, "expected": 1})
        self.assertEqual(concordance.search(self.conn, self.north, "gauge"), [])
        self.assertEqual(concordance.explain_index(self.conn, {"cabinet": self.north})["inventory"], [])

    def test_query_only_stopwords_yields_no_unbounded_listing(self):
        self.assertEqual(concordance.search(self.conn, self.north, "what was it"), [])
        followup = concordance.search(self.conn, self.north, "what was it", anchors=("hardwood",))
        self.assertEqual([item.minute for item in followup], [self.minute])

    def test_abbreviation_uses_live_chapter_expansion_and_no_other_cabinet(self):
        short = {"cabinet": self.north, "spelling": "SGX", "expansion": "hardwood gauge"}
        term = concordance.set_expansion(self.conn, {**short, "expected": 0})
        self.assertEqual(term["revision"], 1)
        self.assertEqual(concordance.search(self.conn, self.south, "SGX"), [])
        hit = concordance.search(self.conn, self.north, "SGX")
        self.assertEqual(hit[0].minute, self.minute)
        concordance.retire_expansion(self.conn, {**short, "expected": 1})
        self.assertEqual(concordance.search(self.conn, self.north, "SGX"), [])
