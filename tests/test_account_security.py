"""Offline security regressions: replay, expiry, CAS, ownership and revocation."""
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from s3_store import S3Store
from test_s3_store import FakeS3
from passwords import hash_password, verify_password
import account_security as security


class AccountSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.encoded = hash_password("old-password")

    def setUp(self):
        self.store = S3Store(client=FakeS3())
        self.store.create_account("admin", self.encoded, "admin@example.com", "ADMIN", bootstrap=True)
        self.store.create_account("alice", self.encoded, "alice@example.com")
        self.actor = dict(self.store.accounts()["alice"], username="alice")
        self.patches = [patch.object(security, "user_store", return_value=self.store),
                        patch.object(security, "auth_config", return_value={"email_enabled": True, "email_sender": "test@example.com"}),
                        patch("auth.require_role", side_effect=lambda *roles: self.actor if self.actor["role"] in roles else self.deny()),
                        patch.object(security, "_send")]
        self.send = None
        for item in self.patches:
            self.send = item.start()
            self.addCleanup(item.stop)

    def deny(self):
        raise PermissionError("denied")

    def issue(self, purpose="reset"):
        security.request_code("alice@example.com", purpose)
        return self.send.call_args.args[1]

    def test_reset_token_is_hashed_single_use_and_revokes_sessions(self):
        token = self.issue()
        account = self.store.accounts()["alice"]
        self.assertNotIn(token, str(account))
        security.confirm_code("alice@example.com", token, "reset", "new-password", "new-password")
        updated = self.store.accounts()["alice"]
        self.assertTrue(verify_password("new-password", updated["password_hash"]))
        self.assertEqual(updated["session_version"], 1)
        self.assertEqual(updated["user_id"], account["user_id"])
        with self.assertRaises(ValueError):
            security.confirm_code("alice@example.com", token, "reset", "other-pass", "other-pass")

    def test_wrong_attempts_persist_across_requests(self):
        token = self.issue()
        for _ in range(5):
            with self.assertRaises(ValueError):
                security.confirm_code("alice@example.com", "wrong", "reset", "new-password", "new-password")
        with self.assertRaises(ValueError):
            security.confirm_code("alice@example.com", token, "reset", "new-password", "new-password")

    def test_expiry_resend_cooldown_unknown_and_disabled(self):
        with patch.object(security.time, "time", return_value=1000):
            token = self.issue()
            security.request_code("alice@example.com", "reset")
            security.request_code("absent@example.com", "reset")
        self.assertEqual(self.send.call_count, 1)
        with patch.object(security.time, "time", return_value=1601), self.assertRaises(ValueError):
            security.confirm_code("alice@example.com", token, "reset", "new-password", "new-password")

    def test_change_requires_current_password_and_invalidates_tokens(self):
        self.issue()
        with self.assertRaises(ValueError):
            security.change_password("wrong", "new-password", "new-password")
        security.change_password("old-password", "new-password", "new-password")
        account = self.store.accounts()["alice"]
        self.assertEqual(account["session_version"], 1)
        self.assertNotIn("security_challenges", account)

    def test_admin_status_guard_and_reenable_does_not_restore_old_session(self):
        with self.assertRaises(PermissionError):
            security.set_user_enabled("alice", False)
        self.actor = dict(self.store.accounts()["admin"], username="admin")
        security.set_user_enabled("alice", False)
        security.set_user_enabled("alice", True)
        self.assertEqual(self.store.accounts()["alice"]["session_version"], 2)
        with self.assertRaises(ValueError):
            security.set_user_enabled("admin", False)

    def test_verify_ownership_and_consumption(self):
        token = self.issue("verify")
        security.confirm_code("alice@example.com", token, "verify")
        self.assertTrue(self.store.accounts()["alice"]["email_verified"])
        with self.assertRaises(ValueError):
            security.confirm_code("alice@example.com", token, "verify")
        with self.assertRaises(PermissionError):
            security.request_code("admin@example.com", "verify")

    def test_conflict_does_not_lose_concurrent_profile_or_password_reset(self):
        token = self.issue()
        def consume_concurrently():
            security.confirm_code("alice@example.com", token, "reset", "winner-pass", "winner-pass")
        self.store.client.before_put = consume_concurrently
        with self.assertRaises(ValueError):
            security.confirm_code("alice@example.com", token, "reset", "loser-pass", "loser-pass")
        self.assertTrue(verify_password("winner-pass", self.store.accounts()["alice"]["password_hash"]))

    def test_summary_preserves_history_and_deduplication(self):
        self.store.save("user", "job", {"title": "Senior Python"})
        first = self.store.apply("user", "job", {"title": "Senior Python"})
        self.store.update_status("user", "job", "INTERVIEW")
        second = self.store.apply("user", "job", {"title": "Senior Python"})
        self.assertEqual(first["application_id"], second["application_id"])
        self.assertEqual(second["status"], "INTERVIEW")
        self.assertEqual(self.store.state("user")["saved"]["job"]["job_summary"]["title"], "Senior Python")

    def test_login_limit_is_shared_and_window_expires(self):
        with patch.object(security.time, "time", return_value=1000):
            for _ in range(10):
                self.assertTrue(security.reserve_login_attempt(self.store, "alice"))
            another_host = S3Store(client=self.store.client)
            self.assertFalse(security.reserve_login_attempt(another_host, "alice"))
        with patch.object(security.time, "time", return_value=1301):
            self.assertTrue(security.reserve_login_attempt(self.store, "alice"))


if __name__ == "__main__":
    unittest.main()
