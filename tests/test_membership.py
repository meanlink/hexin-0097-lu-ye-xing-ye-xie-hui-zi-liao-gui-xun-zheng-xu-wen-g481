from domain import membership
from domain.seed import NOW
from runtime.errors import BusinessError
from tests.fixture import CabinetCase


class MembershipTests(CabinetCase):
    def test_grants_list_no_other_chapter_details(self):
        accessible = membership.active_cabinets(self.conn, self.credentials)
        self.assertEqual([item["cabinet"] for item in accessible["accessible"]], [self.north])
        self.assertNotIn("reader_key", accessible)

    def test_same_identity_bad_key_cannot_list_grants(self):
        with self.assertRaisesRegex(BusinessError, "credential"):
            membership.active_cabinets(self.conn, {**self.credentials, "reader_key": "wrong-known-key"})
        with self.assertRaisesRegex(BusinessError, "credential"):
            membership.active_cabinets(self.conn, {**self.credentials, "member": "Not enrolled"})

    def test_grant_end_is_exclusive_and_cannot_be_backdated_by_client(self):
        before = membership.authorize(self.conn, "Ada", self.north, NOW + 3599)
        self.assertEqual(before["expiry"], NOW + 3600)
        self.clock.return_value = NOW + 3600
        accessible = membership.active_cabinets(self.conn, {**self.credentials, "now": NOW})
        self.assertEqual(accessible["accessible"], [])

    def test_revoked_version_cannot_be_reused_for_new_grant(self):
        revoke = membership.revoke(self.conn, {"member": "Ada", "cabinet": self.north, "expected": 1})
        self.assertEqual(revoke["revision"], 2)
        grant = {"member": "Ada", "cabinet": self.north, "start": NOW, "expiry": NOW + 40}
        with self.assertRaisesRegex(BusinessError, "revision"):
            membership.grant(self.conn, {**grant, "expected": 1})
        accepted = membership.grant(self.conn, {**grant, "expected": 2})
        self.assertEqual(accepted["revision"], 3)

    def test_disabling_reader_completes_all_grant_revocations(self):
        membership.disable(self.conn, {"member": "Ada"})
        self.assertTrue(membership.record(self.conn, "Ada", self.north)["closed"])
        with self.assertRaisesRegex(BusinessError, "disabled"):
            membership.grant(self.conn, {"member": "Ada", "cabinet": self.south, "expected": 0,
                                         "start": NOW, "expiry": NOW + 90})

    def test_grant_cannot_be_effective_before_its_latest_edition(self):
        data = {"member": "Ada", "cabinet": self.north, "expected": 1, "start": NOW-241, "expiry": NOW+60}
        with self.assertRaisesRegex(BusinessError, "roll back"):
            membership.grant(self.conn, data)
        self.assertEqual(membership.record(self.conn, "Ada", self.north)["revision"], 1)

    def test_secret_is_salted_and_grant_resp_has_no_member_verifier(self):
        membership.register(self.conn, {**self.credentials, "member": "Bela"})
        rows = self.conn.execute("SELECT verifier FROM reader_accounts ORDER BY member").fetchall()
        self.assertNotEqual(rows[0][0], rows[1][0])
        self.assertNotIn(self.credentials["reader_key"], rows[0][0])

    def test_key_rotation_bumps_grants_and_invalidates_previous_credential(self):
        new = "north-enamel-workbench-key-54"
        result = membership.rotate_key(self.conn, {**self.credentials, "new_key": new})
        self.assertEqual(result["grants_revised"], 1)
        with self.assertRaisesRegex(BusinessError, "credential"):
            membership.check_identity(self.conn, self.credentials)
        self.assertEqual(membership.check_identity(self.conn, {**self.credentials, "reader_key": new}), "Ada")
        trace = membership.review_grant(self.conn, {"member": "Ada", "cabinet": self.north})
        self.assertEqual([entry["action"] for entry in trace["changes"]], ["grant", "rotate"])
        self.assertEqual(trace["grant"]["revision"], 2)
