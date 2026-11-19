"""Password recovery preserves identity, roles and concurrent account changes."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from reset_admin_password import reset_admin_password
from s3_store import S3Store
from test_s3_store import FakeS3


class AdminRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.store = S3Store(client=FakeS3())
        self.store.create_account("admin", "old-hash", "a@example.com", "ADMIN", bootstrap=True)
        self.store.create_account("alice", "alice-hash", "u@example.com")

    def test_reset_preserves_identity_and_other_accounts(self):
        old = dict(self.store.accounts()["admin"])
        self.store.save("example-user-id", "job-1")
        self.store.client.before_put = lambda: self.store.create_account("bob", "bob-hash", "b@example.com")
        reset_admin_password(self.store, "admin", "a@example.com", "new-hash")
        accounts = self.store.accounts()
        self.assertEqual(accounts["admin"]["password_hash"], "new-hash")
        for field in ("user_id", "email", "role", "enabled", "created_at"):
            self.assertEqual(accounts["admin"][field], old[field])
        self.assertEqual(accounts["alice"]["password_hash"], "alice-hash")
        self.assertIn("bob", accounts)
        self.assertTrue(self.store.is_saved("example-user-id", "job-1"))

    def test_wrong_email_or_non_admin_cannot_reset(self):
        for username, email in (("admin", "wrong@example.com"), ("alice", "u@example.com"), ("missing", "a@example.com")):
            with self.assertRaises(ValueError):
                reset_admin_password(self.store, username, email, "new-hash")
        self.assertEqual(self.store.accounts()["admin"]["password_hash"], "old-hash")
