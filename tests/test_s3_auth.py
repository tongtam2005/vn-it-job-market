"""Test S3-backed account role checks and ADMIN-only account creation."""
from unittest.mock import patch, Mock
import test_auth
from s3_store import S3Store, StorageError
from test_s3_store import FakeS3


class S3AuthTests(test_auth.AuthenticationTests):
    def test_s3_login_revocation_and_outage(self):
        store = S3Store(client=FakeS3())
        store.create_account("admin", self.encoded, "admin@example.com", "ADMIN", bootstrap=True)
        store.create_account("alice", self.encoded, "alice@example.com")
        self.st.secrets = {"auth": {"backend": "s3"}}
        with patch("user_storage.user_store", return_value=store):
            self.assertTrue(self.auth.login("alice", self.password))
            self.assertEqual(self.auth.current_user()["role"], "USER")
            with self.assertRaises(test_auth.StopExecution):
                self.auth.require_role("ADMIN")
            self.auth.logout()
            self.assertTrue(self.auth.login("admin", self.password))
            store.client.fail = True
            self.assertIsNone(self.auth.current_user())
            with self.assertRaises(test_auth.StopExecution):
                self.auth.require_role("ADMIN")
            store.client.fail = False
            store.update("accounts.json", {"accounts": {}}, lambda data: data["accounts"]["admin"].update(enabled=False))
            self.assertIsNone(self.auth.current_user())

    def test_admin_create_user_service(self):
        import importlib, sys
        sys.modules.pop("personal_service", None)
        service = importlib.import_module("personal_service")
        store = Mock()
        with patch("personal_service.user_store", return_value=store):
            with self.assertRaises(test_auth.StopExecution):
                service.create_user("newuser", self.password, "user@example.com")
            self.assertTrue(self.auth.login("alice", self.password))
            with self.assertRaises(test_auth.StopExecution):
                service.create_user("newuser", self.password, "user@example.com")
            store.create_account.assert_not_called()
            self.auth.logout()
            self.assertTrue(self.auth.login("admin", self.password))
            service.create_user("Newuser", self.password, "user@example.com")
            args, kwargs = store.create_account.call_args
            self.assertEqual(args[0], "newuser")
            self.assertTrue(self.auth.verify_password(self.password, args[1]))
            self.assertEqual(kwargs["role"], "USER")
        sys.modules.pop("personal_service", None)
