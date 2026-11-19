"""Persistence, isolation, idempotency, and authenticated action tests."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from s3_store import S3Store
from test_s3_store import FakeS3
from moderation_store import ModerationStore
import test_auth


class ActionAuthorizationTests(test_auth.AuthenticationTests):
    def test_table_details_use_ordered_ids_and_ignore_other_cells(self):
        import importlib
        sys.modules.pop("job_components", None)
        components = importlib.import_module("job_components")
        self.auth.init_session()
        self.st.session_state.pending_action = "save"
        self.st.session_state["table"] = {"selection": {"cells": [(1, "_details")]}}
        components.open_table_job("table", ["newer", "older"])
        self.assertEqual(self.st.session_state.selected_job_id, "older")
        self.assertIsNone(self.st.session_state.pending_action)
        for cells in ([(0, "title")], [(5, "_details")], [(-1, "_details")], []):
            self.st.session_state["table"] = {"selection": {"cells": cells}}
            self.st.session_state.pending_action = "apply"
            components.open_table_job("table", ["newer", "older"])
            self.assertEqual(self.st.session_state.selected_job_id, "older")
            self.assertEqual(self.st.session_state.pending_action, "apply")
        sys.modules.pop("job_components", None)

    def test_actions_require_server_session(self):
        import importlib
        sys.modules.pop("job_actions", None)
        actions = importlib.import_module("job_actions")
        with tempfile.TemporaryDirectory() as directory, patch.object(actions, "ModerationStore") as control_factory:
            control_factory.return_value = ModerationStore(Path(directory) / "test_control.json")
            store = S3Store(client=FakeS3())
            for action in ("save", "unsave", "apply"):
                with self.assertRaises(PermissionError):
                    actions.perform_action(action, "job-1", store)
            self.assertTrue(self.auth.login("alice", self.password))
            self.st.session_state.user_id = "bob"
            actions.perform_action("save", "job-1", store)
            self.assertTrue(store.is_saved("alice", "job-1"))
            self.assertFalse(store.is_saved("bob", "job-1"))
            record = actions.perform_action("apply", "job-1", store)
            self.assertEqual(record["user_id"], "alice")
            with self.assertRaises(ValueError):
                actions.perform_action("delete_everything", "job-1", store)
            self.auth.logout()
            with self.assertRaises(PermissionError):
                actions.perform_action("apply", "job-1", store)
        sys.modules.pop("job_actions", None)

    def test_guest_action_preserves_job_and_requests_login(self):
        import importlib
        sys.modules.pop("job_actions", None)
        sys.modules.pop("job_components", None)
        components = importlib.import_module("job_components")
        self.auth.init_session()
        self.st.rerun = lambda: None
        components.request_action("apply", "job-123")
        self.assertEqual(self.st.session_state.selected_job_id, "job-123")
        self.assertEqual(self.st.session_state.pending_action, "apply")
        self.assertTrue(self.auth.login("alice", self.password))
        self.assertEqual(self.st.session_state.selected_job_id, "job-123")
        self.assertEqual(self.st.session_state.pending_action, "apply")
        for url in ("javascript:alert(1)", "https://itviec.com.evil.test/job", None):
            self.assertIsNone(components.source_url(url))
        self.assertEqual(components.source_url("https://itviec.com/it-jobs/example"), "https://itviec.com/it-jobs/example")
        sys.modules.pop("job_actions", None)
        sys.modules.pop("job_components", None)


if __name__ == "__main__":
    unittest.main()

