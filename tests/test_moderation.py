"""Role, persistence, restore, public visibility and concurrency regression tests."""
import importlib
import json
import multiprocessing
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
import test_auth
from job_admin_service import JobAdminService
from moderation_store import ModerationStore, ModerationError, filter_public_jobs


def write_from_process(path, job_id):
    def change(data):
        data["deleted_jobs"][job_id] = dict(job_id=job_id, status="DELETED", is_deleted=True)
        data["audit_log"].append(dict(job_id=job_id, action="DELETE_JOB"))
    ModerationStore(path).update(change)


class ModerationTests(unittest.TestCase):
    setUpClass = classmethod(test_auth.AuthenticationTests.setUpClass.__func__)

    def setUp(self):
        test_auth.AuthenticationTests.setUp(self)
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "control" / "job_moderation.json"
        self.store = ModerationStore(self.path)
        self.jobs = {"itviec_one": dict(job_id="itviec_one", title="Data Engineer", company="ABC", location="Hà Nội", status="ACTIVE"),
                     "itviec_two": dict(job_id="itviec_two", title="Python Developer", company="DEF", location="HCM", status="ACTIVE")}
        self.service = JobAdminService(self.store, lookup=lambda job_id: self.jobs.get(job_id))
        self.st.session_state.update(logged_in=True, _auth_username="admin")

    def tearDown(self):
        self.temp.cleanup()
        sys.modules.pop("job_actions", None)
        test_auth.AuthenticationTests.tearDown(self)

    def test_guest_user_and_spoofed_role_cannot_mutate_or_list(self):
        for identity in (None, "alice"):
            self.st.session_state.update(logged_in=identity is not None, _auth_username=identity, role="ADMIN")
            for operation in (lambda: self.service.delete_job("itviec_one", "Spam"),
                              lambda: self.service.restore_job("itviec_one"),
                              self.service.get_deleted_jobs, self.service.get_audit_log,
                              self.service.get_audit_page, self.service.synchronize_projection):
                with self.assertRaises(PermissionError):
                    operation()
        self.assertFalse(self.path.exists())

    def test_delete_and_restore_are_atomic_and_audited(self):
        record = self.service.delete_job("itviec_one", "Wrong parsing", "Wrong location")
        self.assertTrue(record["is_deleted"])
        self.assertEqual(record["deleted_by"], "admin")
        self.assertTrue(record["deleted_at"].endswith("+07:00"))
        self.assertEqual(ModerationStore(self.path).deleted_ids(), {"itviec_one"})
        event = self.service.get_audit_log()[0]
        self.assertEqual((event["old_status"], event["new_status"]), ("ACTIVE", "DELETED"))
        self.assertEqual(event["reason"], "Wrong parsing")
        restored = self.service.restore_job("itviec_one")
        self.assertFalse(restored["is_deleted"])
        self.assertIsNone(restored["deleted_at"])
        self.assertEqual(self.store.deleted_ids(), set())
        events = self.service.get_audit_log()
        self.assertEqual([event["action"] for event in events], ["DELETE_JOB", "RESTORE_JOB"])
        self.assertNotEqual(events[0]["event_id"], events[1]["event_id"])

    def test_invalid_missing_and_duplicate_operations_do_not_audit(self):
        for job_id, reason, details in (("missing", "Spam", ""), ("itviec_one", "", ""), ("itviec_one", "Other", "")):
            with self.assertRaises(ValueError):
                self.service.delete_job(job_id, reason, details)
        self.assertFalse(self.path.exists())
        self.service.delete_job("itviec_one", "Duplicate")
        with self.assertRaises(ValueError):
            self.service.delete_job("itviec_one", "Spam")
        with self.assertRaises(ValueError):
            self.service.restore_job("missing")
        self.assertEqual(len(self.store.read()["audit_log"]), 1)

    def test_permission_revocation_during_lookup_is_denied(self):
        def lookup(job_id):
            self.st.secrets["auth"]["users"]["admin"]["role"] = "USER"
            return self.jobs[job_id]
        service = JobAdminService(self.store, lookup)
        with self.assertRaises(PermissionError):
            service.delete_job("itviec_one", "Spam")
        self.assertFalse(self.path.exists())

    def test_crawler_cannot_resurrect_deleted_job_and_restore_respects_source(self):
        import pandas as pd
        original = pd.DataFrame(list(self.jobs.values()))
        self.service.delete_job("itviec_one", "Manual moderation")
        self.assertEqual(filter_public_jobs(original, self.store)["job_id"].tolist(), ["itviec_two"])
        # A new crawler snapshot says ACTIVE again; the durable override still wins.
        recrawled = pd.DataFrame(list(self.jobs.values()))
        self.assertEqual(filter_public_jobs(recrawled, ModerationStore(self.path))["job_id"].tolist(), ["itviec_two"])
        self.jobs["itviec_one"]["status"] = "EXPIRED"
        restored = self.service.restore_job("itviec_one")
        self.assertEqual(restored["status"], "EXPIRED")
        self.assertEqual(filter_public_jobs(pd.DataFrame(list(self.jobs.values())), self.store)["job_id"].tolist(), ["itviec_two"])
        self.assertEqual(original.iloc[0]["status"], "ACTIVE")

    def test_restore_missing_job_does_not_invent_source_record(self):
        self.service.delete_job("itviec_one", "Spam")
        del self.jobs["itviec_one"]
        result = self.service.restore_job("itviec_one")
        self.assertEqual(result["status"], "NOT_IN_CURRENT")
        self.assertEqual(self.service.get_audit_log()[-1]["new_status"], "NOT_IN_CURRENT")

    def test_source_status_and_is_deleted_are_respected(self):
        import pandas as pd
        jobs = pd.DataFrame([
            dict(job_id="active", status="ACTIVE", is_deleted="false"),
            dict(job_id="hidden", status="ACTIVE", is_deleted=True),
            dict(job_id="expired", status="EXPIRED", is_deleted=False),
        ])
        self.assertEqual(filter_public_jobs(jobs, self.store)["job_id"].tolist(), ["active"])

    def test_stale_save_apply_blocked_but_unsave_allowed(self):
        from s3_store import S3Store
        from test_s3_store import FakeS3
        sys.modules.pop("job_actions", None)
        actions = importlib.import_module("job_actions")
        personal = S3Store(client=FakeS3())
        personal.save("alice", "itviec_one")
        self.service.delete_job("itviec_one", "Spam")
        self.st.session_state.update(logged_in=True, _auth_username="alice")
        with patch.object(actions, "ModerationStore", return_value=self.store):
            for action in ("save", "apply"):
                with self.assertRaises(ValueError):
                    actions.perform_action(action, "itviec_one", personal)
            self.assertIsNone(personal.application("alice", "itviec_one"))
            actions.perform_action("unsave", "itviec_one", personal)
            self.assertFalse(personal.is_saved("alice", "itviec_one"))

    def test_corrupt_control_fails_closed_and_is_not_overwritten(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("invalid-json", encoding="utf-8")
        with self.assertRaises(ModerationError):
            self.service.delete_job("itviec_one", "Spam")
        self.assertEqual(self.path.read_text(), "invalid-json")

    def test_failed_atomic_write_keeps_previous_state_and_audit(self):
        self.service.delete_job("itviec_one", "Spam")
        before = self.path.read_bytes()
        with patch("moderation_store.os.replace", side_effect=OSError("disk error")):
            with self.assertRaises(ModerationError):
                self.service.delete_job("itviec_two", "Spam")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(list(self.path.parent.glob("*.tmp")))

    def test_cross_process_writers_keep_all_records_and_events(self):
        context = multiprocessing.get_context("spawn")
        processes = [context.Process(target=write_from_process, args=(str(self.path), f"job_{index}")) for index in range(4)]
        try:
            for process in processes:
                process.start()
            for process in processes:
                process.join(15)
                self.assertEqual(process.exitcode, 0)
            data = self.store.read()
            self.assertEqual(len(data["deleted_jobs"]), 4)
            self.assertEqual(len(data["audit_log"]), 4)
        finally:
            for process in processes:
                if process.is_alive():
                    process.terminate()
                    process.join()


if __name__ == "__main__":
    unittest.main()
