"""S3 moderation: CAS, migration preservation, failure handling and shared state."""
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from moderation_store import ModerationStore, ModerationError, filter_public_jobs, get_moderation_store
from s3_moderation_store import S3ModerationStore, initialize_shared_control
from test_s3_store import FakeS3, S3Error

BUCKET = "test-bucket"
PREFIX = "control/moderation/"
EMPTY = {"schema_version": 1, "deleted_jobs": {}, "audit_log": []}


def add_deleted(data, job_id):
    data["deleted_jobs"][job_id] = dict(job_id=job_id, title="Engineer", company="ABC", location="HCM",
        status="DELETED", is_deleted=True, previous_status="ACTIVE", deleted_at="2026-10-27T10:00:00+07:00",
        deleted_by="admin-id", reason="Spam", details="")
    data["audit_log"].append(dict(event_id=job_id, action="DELETE_JOB", job_id=job_id))


class FakeS3WithHead(FakeS3):
    def head_object(self, Bucket, Key):
        if self.fail:
            raise S3Error("AccessDenied")
        if Key not in self.objects:
            raise S3Error("404")
        return {"ETag": self.objects[Key][1]}


class S3ModerationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.client = FakeS3WithHead()
        self.first = S3ModerationStore(self.client, BUCKET, PREFIX)
        self.second = S3ModerationStore(self.client, BUCKET, PREFIX)
        self.first._local_gate = ModerationStore(Path(self.temp.name) / "host1.json")
        self.second._local_gate = ModerationStore(Path(self.temp.name) / "host2.json")
        initialize_shared_control(self.client, BUCKET, PREFIX, EMPTY)

    def tearDown(self):
        self.temp.cleanup()

    def test_migration_retains_deleted_records_and_audit(self):
        local = copy.deepcopy(EMPTY)
        add_deleted(local, "itviec_local")
        client = FakeS3WithHead()
        migrated = initialize_shared_control(client, BUCKET, PREFIX, local)
        self.assertEqual(migrated, local)
        self.assertEqual(initialize_shared_control(client, BUCKET, PREFIX, local), local)
        self.assertEqual(initialize_shared_control(client, BUCKET, PREFIX, EMPTY), local)
        self.assertEqual(local["audit_log"][0]["event_id"], "itviec_local")

    def test_conflicting_migration_does_not_overwrite_remote(self):
        self.first.update(lambda data: add_deleted(data, "itviec_remote"))
        before = copy.deepcopy(self.client.objects)
        local = copy.deepcopy(EMPTY)
        add_deleted(local, "itviec_local")
        with self.assertRaises(ModerationError):
            initialize_shared_control(self.client, BUCKET, PREFIX, local)
        self.assertEqual(self.client.objects, before)

    def test_cross_host_conflict_keeps_both_tombstones_and_audit(self):
        self.client.before_put = lambda: self.second.update(lambda data: add_deleted(data, "itviec_two"))
        self.first.update(lambda data: add_deleted(data, "itviec_one"))
        self.assertEqual(self.second.deleted_ids(), {"itviec_one", "itviec_two"})
        self.assertEqual(len(self.first.read()["audit_log"]), 2)
        raw = self.client.objects[self.first.key][0].decode()
        self.assertEqual(len(raw.splitlines()), 1)
        self.assertEqual(set(self.client.objects), {self.first.key})

    def test_delete_restore_service_uses_one_shared_document(self):
        from job_admin_service import JobAdminService
        job = dict(job_id="itviec_one", title="Engineer", company="ABC", location="HCM", status="ACTIVE")
        service = JobAdminService(self.first, lookup=lambda job_id: job)
        with patch("job_admin_service._current_admin", return_value=dict(user_id="admin-id", role="ADMIN")):
            service.delete_job("itviec_one", "Spam")
            self.assertEqual(self.second.deleted_ids(), {"itviec_one"})
            stamp = self.second.signature()
            service.restore_job("itviec_one")
            self.assertEqual(self.second.deleted_ids(), set())
            self.assertNotEqual(stamp, self.second.signature())
        self.assertEqual([event["action"] for event in self.second.read()["audit_log"]], ["DELETE_JOB", "RESTORE_JOB"])

    def test_missing_denied_and_corrupt_control_fail_closed(self):
        self.client.fail = True
        with self.assertRaises(ModerationError):
            self.first.read()
        self.client.fail = False
        del self.client.objects[self.first.key]
        with self.assertRaises(ModerationError):
            self.first.update(lambda data: add_deleted(data, "itviec_one"))
        self.assertNotIn(self.first.key, self.client.objects)
        self.client.objects[self.first.key] = (b"invalid-json", "corrupt")
        with self.assertRaises(ModerationError):
            self.first.read()
        self.assertEqual(self.client.objects[self.first.key][0], b"invalid-json")

    def test_configured_factory_and_public_filter_use_s3(self):
        import pandas as pd
        self.first.update(lambda data: add_deleted(data, "itviec_one"))
        settings = dict(backend="s3", s3_bucket=BUCKET, s3_prefix=PREFIX)
        with patch("moderation_config.moderation_settings", return_value=settings), patch("s3_moderation_store.S3ModerationStore", return_value=self.second):
            self.assertIs(get_moderation_store(), self.second)
            jobs = pd.DataFrame([dict(job_id="itviec_one", status="ACTIVE"), dict(job_id="itviec_two", status="ACTIVE")])
            self.assertEqual(filter_public_jobs(jobs)["job_id"].tolist(), ["itviec_two"])

    def test_migration_marker_blocks_a_preexisting_local_writer(self):
        import moderation_store
        path = Path(self.temp.name) / "old_control.json"
        marker = path.with_name("migration_marker.json")
        local = ModerationStore(path)
        local.update(lambda data: None)
        before = path.read_bytes()
        marker.write_text("{}")
        with patch.object(moderation_store, "DEFAULT_PATH", path), patch.object(moderation_store, "MIGRATION_MARKER", marker):
            with self.assertRaises(ModerationError):
                local.update(lambda data: add_deleted(data, "itviec_stale"))
        self.assertEqual(path.read_bytes(), before)

    def test_activation_preserves_auth_and_other_toml_sections(self):
        import tomllib
        import deploy_moderation_phase2 as deployment
        root = Path(self.temp.name)
        secrets = root / ".streamlit" / "secrets.toml"
        secrets.parent.mkdir()
        secrets.write_text('[auth]\nbackend="s3"\nallow_registration=true\n[moderation]\nbackend="local"\n[other]\nkeep="value"\n')
        with patch.object(deployment, "ROOT", root):
            deployment.activate_config(BUCKET, PREFIX)
        config = tomllib.loads(secrets.read_text())
        self.assertTrue(config["auth"]["allow_registration"])
        self.assertEqual(config["other"]["keep"], "value")
        self.assertEqual(config["moderation"]["backend"], "s3")
        self.assertEqual(config["moderation"]["s3_bucket"], BUCKET)

    def test_windows_config_fallback_preserves_a_backup(self):
        import tomllib
        import deploy_moderation_phase2 as deployment
        root = Path(self.temp.name)
        secrets = root / ".streamlit" / "secrets.toml"
        secrets.parent.mkdir()
        original = '[auth]\nbackend="s3"\nallow_registration=true\n'
        secrets.write_text(original)
        with patch.object(deployment, "ROOT", root), patch.object(deployment.os, "replace", side_effect=PermissionError("Windows watcher")):
            deployment.activate_config(BUCKET, PREFIX)
        self.assertEqual(tomllib.loads(secrets.read_text())["moderation"]["backend"], "s3")
        self.assertEqual(secrets.with_name("secrets.toml.phase2.bak").read_text(), original)

    def test_owned_table_normalizes_aws_location_without_trailing_slash(self):
        from unittest.mock import Mock
        import deploy_moderation_phase2 as deployment
        glue = Mock()
        glue.get_table.return_value = {"Table": {
            "StorageDescriptor": {"Location": f"s3://{BUCKET}/{PREFIX}".rstrip("/"),
                "SerdeInfo": {"SerializationLibrary": "org.apache.hive.hcatalog.data.JsonSerDe"}},
            "Parameters": {"moderation_owner": "vn-it-job-market-phase2"}}}
        deployment.verify_existing_table(glue, "itviec_moderation_control", "unused", BUCKET, PREFIX)
        glue.get_table.return_value["Table"]["StorageDescriptor"]["Location"] = "s3://other-bucket/"
        with self.assertRaises(RuntimeError):
            deployment.verify_existing_table(glue, "itviec_moderation_control", "unused", BUCKET, PREFIX)

    def test_view_fingerprint_supports_athena_formatting_without_adopting_other_views(self):
        from unittest.mock import Mock
        import base64
        import deploy_moderation_phase2 as deployment
        glue = Mock()
        desired = "CREATE OR REPLACE VIEW vn_it_job_market.test_view AS SELECT 1 AS n"
        original = base64.b64encode(json.dumps({"originalSql": "SELECT 1 n"}).encode()).decode()
        glue.get_table.return_value = {"Table": {"Parameters": {}, "ViewOriginalText": "/* Presto View: " + original + " */"}}
        with self.assertRaises(RuntimeError):
            deployment.verify_existing_table(glue, "test_view", desired, BUCKET, PREFIX)
        glue.get_table.return_value["Table"]["Parameters"] = {
            "moderation_owner": "vn-it-job-market-phase2", "moderation_sql_sha256": deployment.sql_fingerprint(desired),
            "moderation_rendered_sha256": deployment.sql_fingerprint("SELECT 1 n")}
        deployment.verify_existing_table(glue, "test_view", desired, BUCKET, PREFIX)
        changed = base64.b64encode(json.dumps({"originalSql": "SELECT 2 n"}).encode()).decode()
        glue.get_table.return_value["Table"]["ViewOriginalText"] = "/* Presto View: " + changed + " */"
        with self.assertRaises(RuntimeError):
            deployment.verify_existing_table(glue, "test_view", desired, BUCKET, PREFIX)


if __name__ == "__main__":
    unittest.main()
