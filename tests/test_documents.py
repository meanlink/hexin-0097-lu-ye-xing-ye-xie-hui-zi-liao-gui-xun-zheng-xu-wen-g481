from domain import concordance, documents
from domain.seed import NOW
from runtime.errors import BusinessError
from tests.fixture import CabinetCase


class DocumentTests(CabinetCase):
    def deposit(self, **changes):
        return documents.deposit(self.conn, {
            "minute": self.minute, "issued": NOW, "paragraphs": [
                {"page": 6, "parcel": 2, "body": "A mechanical clamp is available."},
                {"page": 5, "parcel": 1, "body": "The desk keeps a spare micrometer."},
            ], **changes,
        })

    def test_edition_creation_does_not_shift_public_head(self):
        row = documents.current(self.conn, self.minute)
        draft = self.deposit()
        current = documents.current(self.conn, self.minute)
        self.assertEqual((draft["revision"], row["head"], current["head"]), (2, 1, 1))
        self.assertEqual(draft["paragraphs"], 2)
        self.assertEqual(len(draft["digest"]), 64)

    def test_duplicate_paragraph_fails_before_any_writes(self):
        same = {"page": 10, "parcel": 1, "body": "This page had two scans."}
        with self.assertRaisesRegex(BusinessError, "Duplicate"):
            self.deposit(paragraphs=[same, same])
        self.assertEqual(self.deposit()["revision"], 2)

    def test_digest_canonical_when_page_order_differs(self):
        data = [{"page": i, "parcel": 1, "body": f"Page content {i}"} for i in (3, 1, 2)]
        self.assertEqual(self.deposit(paragraphs=data)["digest"], self.deposit(paragraphs=list(reversed(data)))["digest"])

    def test_retired_minutes_cannot_receive_editions(self):
        result = documents.withdraw(self.conn, {"minute": self.minute, "expected": 1})
        self.assertEqual((result["removed_revision"], result["withdrawn"]), (1, True))
        with self.assertRaisesRegex(BusinessError, "cannot receive"):
            self.deposit()
        self.assertTrue(documents.current(self.conn, self.minute)["withdrawn"])

    def test_edited_head_refuses_old_withdrawal(self):
        concordance.publish(self.conn, {**self.deposit(), "expected": 1, "now": NOW})
        with self.assertRaisesRegex(BusinessError, "past head"):
            documents.withdraw(self.conn, {"minute": self.minute, "expected": 1})
        self.assertFalse(documents.current(self.conn, self.minute)["withdrawn"])

    def test_scope_of_inventory_respects_cabinet(self):
        north = documents.cabinet_inventory(self.conn, {"cabinet": self.north})
        south = documents.cabinet_inventory(self.conn, {"cabinet": self.south})
        self.assertEqual([entry["minute"] for entry in north["minutes"]], [self.minute])
        self.assertEqual([entry["minute"] for entry in south["minutes"]], ["METAL-06"])

    def test_future_issued_document_cannot_be_published(self):
        draft = self.deposit(issued=NOW + 40)
        with self.assertRaisesRegex(BusinessError, "issuing time"):
            concordance.publish(self.conn, {**draft, "expected": 1, "now": NOW})
        self.assertEqual(documents.current(self.conn, self.minute)["head"], 1)
