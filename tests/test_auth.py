"""Offline security tests; no AWS connection or Streamlit installation required."""
import importlib
from pathlib import Path
import sys
import types
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from passwords import hash_password, verify_password


class State(dict):
    __getattr__ = dict.__getitem__
    __setattr__ = dict.__setitem__


class StopExecution(Exception):
    pass


class AuthenticationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = "test-password-for-auth"
        cls.encoded = hash_password(cls.password)

    def setUp(self):
        self.original = {key: sys.modules.get(key) for key in ("streamlit", "streamlit.errors", "auth")}
        self.st = types.ModuleType("streamlit")
        self.st.session_state = State()
        self.st.secrets = {"auth": {"users": {
            name: dict(user_id=name, role=role, password_hash=self.encoded)
            for name, role in (("alice", "USER"), ("admin", "ADMIN"))
        }}}
        self.st.error = lambda message: None
        self.st.dialog = lambda *args, **kwargs: lambda function: function
        def stop():
            raise StopExecution()
        self.st.stop = stop
        errors = types.ModuleType("streamlit.errors")
        errors.StreamlitSecretNotFoundError = FileNotFoundError
        sys.modules.update({"streamlit": self.st, "streamlit.errors": errors})
        sys.modules.pop("auth", None)
        self.auth = importlib.import_module("auth")

    def tearDown(self):
        for key, value in self.original.items():
            if value is None:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = value

    def test_passwords(self):
        self.assertTrue(verify_password(self.password, self.encoded))
        for encoded in ("plaintext", "pbkdf2_sha256$1$a$b", "", None):
            self.assertFalse(verify_password(self.password, encoded))
        self.assertFalse(verify_password("wrong", self.encoded))
        self.assertNotEqual(hash_password(self.password), self.encoded)

    def test_guest_and_user_are_denied_admin(self):
        self.assertIsNone(self.auth.current_user())
        with self.assertRaises(StopExecution):
            self.auth.require_role("ADMIN")
        self.assertTrue(self.auth.login("alice", self.password))
        self.st.session_state.role = "ADMIN"
        with self.assertRaises(StopExecution):
            self.auth.require_role("ADMIN")

    def test_admin_and_logout(self):
        self.assertTrue(self.auth.login(" ADMIN ", self.password))
        self.assertEqual(self.auth.require_role("ADMIN")["user_id"], "admin")
        self.auth.logout()
        self.assertIsNone(self.auth.current_user())
        self.assertEqual(self.st.session_state.role, "GUEST")
        with self.assertRaises(StopExecution):
            self.auth.require_role("ADMIN")

    def test_wrong_password_and_session_throttle(self):
        self.assertFalse(self.auth.login("alice", "wrong"))
        self.assertFalse(self.auth.login("alice", self.password))
        self.st.session_state._login_retry_at = 0
        self.assertTrue(self.auth.login("alice", self.password))

    def test_pending_job_preserved_at_login(self):
        self.st.session_state.update(selected_job_id="itviec_example", pending_action="apply")
        self.assertTrue(self.auth.login("alice", self.password))
        self.assertEqual(self.st.session_state.selected_job_id, "itviec_example")
        self.assertEqual(self.st.session_state.pending_action, "apply")

    def test_session_version_change_requires_reauthentication(self):
        self.assertTrue(self.auth.login("alice", self.password))
        self.st.secrets["auth"]["users"]["alice"]["session_version"] = 1
        self.assertIsNone(self.auth.current_user())
        self.assertTrue(self.auth.login("alice", self.password))
        self.assertEqual(self.st.session_state._auth_version, 1)

    def test_account_removed_or_role_revoked(self):
        self.assertTrue(self.auth.login("admin", self.password))
        self.st.secrets["auth"]["users"]["admin"]["role"] = "USER"
        with self.assertRaises(StopExecution):
            self.auth.require_role("ADMIN")
        del self.st.secrets["auth"]["users"]["admin"]
        self.assertIsNone(self.auth.current_user())

    def test_missing_configuration_remains_guest(self):
        self.st.secrets = {}
        self.assertIsNone(self.auth.current_user())
        self.assertFalse(self.auth.login("unknown", self.password))


if __name__ == "__main__":
    unittest.main()
