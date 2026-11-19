"""Self registration cannot choose ADMIN and preserves the pending job."""
import importlib
import sys
import unittest
from unittest.mock import patch

import test_auth
from s3_store import S3Store, StorageError
from test_s3_store import FakeS3


class RegistrationTests(unittest.TestCase):
    setUpClass = classmethod(test_auth.AuthenticationTests.setUpClass.__func__)
    def setUp(self):
        test_auth.AuthenticationTests.setUp(self)
        sys.modules.pop("registration", None)
        self.registration = importlib.import_module("registration")
        self.store = S3Store(client=FakeS3())
        self.st.secrets = {"auth": {"backend": "s3", "allow_registration": True}}
        self.patch_store = patch("registration.user_store", return_value=self.store)
        self.patch_store.start()

    def tearDown(self):
        self.patch_store.stop()
        sys.modules.pop("registration", None)
        test_auth.AuthenticationTests.tearDown(self)

    # Keep only registration-specific tests; auth is covered separately.
    def test_registration_login_and_pending_job(self):
        self.auth.init_session()
        self.st.session_state.update(selected_job_id="job-1", pending_action="apply")
        username = self.registration.register_user(" NEW@example.com ", "abcdefgh", "abcdefgh")
        account = self.store.accounts()["new@example.com"]
        self.assertEqual(account["role"], "USER")
        self.assertEqual(account["email"], "new@example.com")
        self.assertNotEqual(account["password_hash"], "abcdefgh")
        self.assertTrue(self.auth.verify_password("abcdefgh", account["password_hash"]))
        with patch("user_storage.user_store", return_value=self.store):
            self.assertTrue(self.auth.login(username, "abcdefgh"))
            with self.assertRaises(test_auth.StopExecution):
                self.auth.require_role("ADMIN")
        self.assertEqual(self.st.session_state.selected_job_id, "job-1")
        self.assertEqual(self.st.session_state.pending_action, "apply")

    def test_registration_validation_and_disable(self):
        for email, password, confirmation in (
            ("invalid-email", "abcdefgh", "abcdefgh"),
            ("a@example.com", "1234567", "1234567"),
            ("a@example.com", "abcdefgh", "different"),
        ):
            self.st.session_state._signup_retry_at = 0
            with self.assertRaises(ValueError):
                self.registration.register_user(email, password, confirmation)
        self.assertEqual(self.store.accounts(), {})
        self.st.secrets["auth"]["allow_registration"] = False
        with self.assertRaises(ValueError):
            self.registration.register_user("a@example.com", "abcdefgh", "abcdefgh")

    def test_duplicate_email_and_concurrent_registration(self):
        self.store.create_account("existing", self.encoded, "existing@example.com")
        self.store.client.before_put = lambda: self.store.create_account("other", self.encoded, "same@example.com")
        with self.assertRaises(ValueError):
            self.registration.register_user("SAME@example.com", "abcdefgh", "abcdefgh")
        self.assertNotIn("same@example.com", self.store.accounts())
        self.st.session_state._signup_retry_at = 0
        with self.assertRaises(ValueError):
            self.registration.register_user("EXISTING@example.com", "abcdefgh", "abcdefgh")

    def test_s3_failure_does_not_login(self):
        self.store.client.fail = True
        with self.assertRaises(StorageError):
            self.registration.register_user("new@example.com", "abcdefgh", "abcdefgh")
        self.auth.init_session()
        self.assertFalse(self.st.session_state.logged_in)



    def test_legacy_admin_can_login_with_email(self):
        self.store.create_account("admin", self.encoded, "admin@gmail.com", "ADMIN", bootstrap=True)
        original_id = self.store.accounts()["admin"]["user_id"]
        with patch("user_storage.user_store", return_value=self.store):
            self.assertTrue(self.auth.login(" ADMIN@gmail.com ", self.password))
            self.assertEqual(self.auth.current_user()["role"], "ADMIN")
            self.assertEqual(self.auth.current_user()["user_id"], original_id)
            self.assertEqual(self.st.session_state._auth_username, "admin")
