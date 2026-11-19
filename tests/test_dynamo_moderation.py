"""DynamoDB transactions, audit pagination, authoritative filtering and projection safety."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
import uuid
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from dynamo_codec import encode_item, decode_item
from dynamo_moderation_store import DynamoModerationStore, META_KEY
from moderation_store import ModerationStore, ModerationError, filter_public_jobs
from fake_dynamo import FakeDynamo
from test_s3_moderation import FakeS3WithHead
from test_s3_store import S3Error


class ProjectionS3(FakeS3WithHead):
    def __init__(self):
        super().__init__()
        self.metadata = {}
        self.fail_put = False

    def put_object(self, **kwargs):
        if self.fail_put:
            raise S3Error("AccessDenied")
        super().put_object(**kwargs)
        self.metadata[kwargs["Key"]] = kwargs.get("Metadata", {})
        return {"ETag": self.objects[kwargs["Key"]][1]}

    def head_object(self, **kwargs):
        result = super().head_object(**kwargs)
        result["Metadata"] = self.metadata.get(kwargs["Key"], {})
        return result


class DynamoModerationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.ddb, self.s3 = FakeDynamo(), ProjectionS3()
        self.first = DynamoModerationStore(self.ddb, self.s3, "state", "audit", "test-bucket")
        self.second = DynamoModerationStore(self.ddb, self.s3, "state", "audit", "test-bucket")
        self.first._local_gate = ModerationStore(Path(self.temp.name) / "host1.json")
        self.second._local_gate = ModerationStore(Path(self.temp.name) / "host2.json")
        self.ddb.put_item(TableName="state", Item=encode_item(dict(record_id=META_KEY, project="vn-it-job-market",
            schema_version=1, status="READY", revision=0, deleted_count=0, audit_count=0, migration_id="migration-1",
            audit_table="audit", projection_bucket="test-bucket", projection_prefix="control/moderation/")))
        self.first.sync_projection()

    def tearDown(self):
        self.temp.cleanup()

    def record(self, job_id="itviec_one"):
        return dict(job_id=job_id, title="Engineer", company="ABC", location="HCM", status="DELETED", is_deleted=True,
                    deleted_at="2026-10-27T10:00:00+07:00", deleted_by="admin", previous_status="ACTIVE", reason="Spam", details="")

    def event(self, job_id="itviec_one", action="DELETE_JOB"):
        return dict(event_id=str(uuid.uuid4()), action=action, job_id=job_id, timestamp="2026-10-27T10:00:00+07:00",
                    admin_user_id="admin", old_status="ACTIVE", new_status="DELETED", reason="Spam", title="Engineer", company="ABC")

    def test_transaction_writes_state_and_audit_or_neither(self):
        before = copy.deepcopy(self.ddb.tables)
        self.ddb.fail_transaction = True
        with self.assertRaises(ModerationError):
            self.first.commit_delete(self.record(), self.event())
        self.assertEqual(self.ddb.tables, before)
        self.ddb.fail_transaction = False
        self.first.commit_delete(self.record(), self.event())
        self.assertTrue(self.second.is_deleted("itviec_one"))
        self.assertEqual(self.first.metadata()["audit_count"], 1)
        self.assertEqual(len(self.ddb.tables["audit"]), 1)
        self.assertEqual(self.second.list_audit()["records"][0]["admin_user_id"], "admin")

    def test_conflict_retry_retains_both_job_changes_and_events(self):
        self.ddb.before_tx = lambda: self.second.commit_delete(self.record("itviec_two"), self.event("itviec_two"))
        self.first.commit_delete(self.record(), self.event())
        self.assertEqual(self.first.deleted_ids(), {"itviec_one", "itviec_two"})
        self.assertEqual(self.first.metadata()["revision"], 2)
        self.assertEqual(len(self.ddb.tables["audit"]), 2)

    def test_lost_success_response_does_not_duplicate_event(self):
        self.ddb.lose_response = True
        self.first.commit_delete(self.record(), self.event())
        self.assertEqual(self.first.metadata()["revision"], 1)
        self.assertEqual(len(self.ddb.tables["audit"]), 1)
        with self.assertRaises(ValueError):
            self.first.commit_delete(self.record(), self.event())
        self.assertEqual(len(self.ddb.tables["audit"]), 1)

    def test_restore_keeps_audit_and_paginates_in_commit_order(self):
        for index in range(6):
            job_id = f"itviec_{index}"
            self.first.commit_delete(self.record(job_id), self.event(job_id))
        self.first.commit_restore("itviec_0", dict(job_id="itviec_0", status="ACTIVE", is_deleted=False, deleted_at=None, deleted_by=None), self.event("itviec_0", "RESTORE_JOB"))
        self.assertFalse(self.first.is_deleted("itviec_0"))
        first = self.first.list_audit(limit=3)
        second = self.first.list_audit(limit=3, cursor=first["next_cursor"])
        third = self.first.list_audit(limit=3, cursor=second["next_cursor"])
        rows = first["records"] + second["records"] + third["records"]
        self.assertEqual([row["revision"] for row in rows], list(range(7, 0, -1)))
        self.assertEqual(len({row["event_id"] for row in rows}), 7)
        self.assertIsNone(third["next_cursor"])

    def test_public_batch_checks_are_strong_and_do_not_scan_audit(self):
        import pandas as pd
        self.first.commit_delete(self.record(), self.event())
        self.ddb.unprocessed_once = True
        ids = ["itviec_one"] + [f"active_{index}" for index in range(204)]
        scans_before = self.ddb.scans
        # Exercise authoritative batch reads directly; UI filtering may now use a
        # revision-keyed state snapshot depending on the Streamlit test runtime.
        self.assertEqual(self.first.deleted_ids_for(ids), {"itviec_one"})
        self.assertEqual(self.ddb.scans, scans_before)
        self.assertTrue(all(size <= 100 for size in self.ddb.batch_sizes))
        jobs = pd.DataFrame([dict(job_id=job_id, status="ACTIVE") for job_id in ids])
        with patch.object(self.ddb, "scan", wraps=self.ddb.scan) as scans:
            visible = filter_public_jobs(jobs, self.first)
            self.assertTrue(all(call.kwargs["TableName"] == "state" for call in scans.call_args_list))
        self.assertEqual(len(visible), 204)
        self.assertNotIn("itviec_one", visible["job_id"].tolist())
        self.ddb.unprocessed_always = True
        with self.assertRaises(ModerationError):
            self.first.deleted_ids_for(["itviec_one"])

    def test_missing_or_inconsistent_metadata_fails_closed(self):
        self.ddb.tables["state"].pop((META_KEY,))
        with self.assertRaises(ModerationError):
            self.first.deleted_ids_for(["itviec_one"])

    def test_zero_deleted_count_avoids_empty_key_batch_reads(self):
        self.assertEqual(self.first.deleted_ids_for([f"job_{index}" for index in range(822)]), set())
        self.assertEqual(self.ddb.batch_sizes, [])

    def test_batch_retries_if_moderation_changes_between_reads(self):
        self.first.commit_delete(self.record(), self.event())
        self.ddb.before_batch = lambda: self.second.commit_delete(self.record("itviec_two"), self.event("itviec_two"))
        self.assertEqual(self.first.deleted_ids_for(["itviec_one", "itviec_two"]), {"itviec_one", "itviec_two"})

    def test_old_projection_never_overwrites_a_newer_host_snapshot(self):
        self.first.commit_delete(self.record(), self.event())
        def other_publisher():
            self.second.commit_delete(self.record("itviec_two"), self.event("itviec_two"))
            self.second.sync_projection()
        self.s3.before_put = other_publisher
        self.first.sync_projection()
        projection = json.loads(self.s3.objects["control/moderation/job_moderation.json"][0])
        self.assertEqual(projection["revision"], 2)
        self.assertEqual(set(projection["deleted_jobs"]), {"itviec_one", "itviec_two"})
        self.assertEqual(projection["schema_version"], 2)
        self.assertEqual(projection["audit_log"], [])

    def test_projection_failure_preserves_transaction_and_retries_without_audit_duplicate(self):
        from job_admin_service import JobAdminService
        service = JobAdminService(self.first, lookup=lambda job_id: dict(job_id=job_id, title="Engineer", company="ABC", location="HCM", status="ACTIVE"))
        self.s3.fail_put = True
        with patch("job_admin_service._current_admin", return_value=dict(user_id="admin", role="ADMIN")):
            result = service.delete_job("itviec_one", "Spam")
        self.assertTrue(result["_projection_pending"])
        self.assertTrue(self.first.is_deleted("itviec_one"))
        self.assertEqual(len(self.ddb.tables["audit"]), 1)
        self.s3.fail_put = False
        self.first.signature()
        self.assertEqual(len(self.ddb.tables["audit"]), 1)
        projection = json.loads(self.s3.objects["control/moderation/job_moderation.json"][0])
        self.assertIn("itviec_one", projection["deleted_jobs"])
