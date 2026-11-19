"""Migration preserves complete legacy audit, fences old writers and resumes safely."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from fake_dynamo import FakeDynamo
from test_dynamo_moderation import ProjectionS3
from dynamo_moderation_store import DynamoModerationStore
from moderation_store import ModerationStore, ModerationError
from s3_moderation_store import S3ModerationStore
import deploy_moderation_phase3 as deployment


class DynamoMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.ddb, self.s3 = FakeDynamo(), ProjectionS3()
        self.key = "control/moderation/job_moderation.json"
        self.source = dict(schema_version=1, deleted_jobs={"itviec_one": dict(job_id="itviec_one", title="Engineer",
            company="ABC", location="HCM", status="DELETED", is_deleted=True, reason="Spam", details="legacy",
            deleted_at="2026-10-27T10:00:00+07:00", deleted_by="old-admin", previous_status="ACTIVE")},
            audit_log=[dict(action="DELETE_JOB", job_id="itviec_one", admin_user_id="old-admin", timestamp="2026-10-27T10:00:00+07:00")])
        self.raw = (json.dumps(self.source) + "\n").encode()
        self.s3.put_object(Bucket=deployment.BUCKET, Key=self.key, Body=self.raw, ServerSideEncryption="AES256")

    def tearDown(self):
        self.temp.cleanup()

    def test_backup_fence_import_and_resume_preserve_audit_and_state(self):
        source, migration = deployment.freeze_source(self.s3, self.ddb, "state", "audit")
        self.assertEqual(source, self.source)
        self.assertEqual(self.s3.objects[migration["backup_key"]][0], self.raw)
        legacy = S3ModerationStore(self.s3, deployment.BUCKET)
        legacy._local_gate = ModerationStore(Path(self.temp.name) / "old_gate.json")
        with self.assertRaises(ModerationError):
            legacy.update(lambda data: data["deleted_jobs"].clear())
        deployment.import_source(self.ddb, "state", "audit", source, migration)
        store = DynamoModerationStore(self.ddb, self.s3, "state", "audit", deployment.BUCKET)
        store._local_gate = ModerationStore(Path(self.temp.name) / "new_gate.json")
        self.assertTrue(store.is_deleted("itviec_one"))
        audit = store.list_audit()["records"][0]
        for key, value in self.source["audit_log"][0].items():
            self.assertEqual(audit[key], value)
        store.commit_restore("itviec_one", dict(job_id="itviec_one", status="ACTIVE", is_deleted=False, deleted_at=None, deleted_by=None),
            dict(event_id="new-restore", action="RESTORE_JOB", job_id="itviec_one", timestamp="2026-10-27T11:00:00+07:00", admin_user_id="new-admin"))
        store.sync_projection()
        before = copy.deepcopy(self.ddb.tables)
        resumed_source, resumed = deployment.freeze_source(self.s3, self.ddb, "state", "audit")
        deployment.import_source(self.ddb, "state", "audit", resumed_source, resumed)
        self.assertEqual(self.ddb.tables, before)
        self.assertFalse(store.is_deleted("itviec_one"))
        self.assertEqual(store.metadata()["audit_count"], 2)
        self.assertEqual(self.s3.objects[migration["backup_key"]][0], self.raw)

    def test_source_changed_before_freeze_is_not_lost(self):
        updated = copy.deepcopy(self.source)
        updated["audit_log"].append(dict(action="LEGACY_EVENT", timestamp="2026-10-27T10:01:00+07:00"))
        def legacy_write():
            self.s3.put_object(Bucket=deployment.BUCKET, Key=self.key, Body=json.dumps(updated).encode(),
                ServerSideEncryption="AES256", IfMatch=self.s3.objects[self.key][1])
        self.s3.before_put = legacy_write
        source, migration = deployment.freeze_source(self.s3, self.ddb, "state", "audit")
        self.assertEqual(source, updated)
        self.assertEqual(json.loads(self.s3.objects[migration["backup_key"]][0]), updated)

    def test_existing_target_from_another_migration_is_not_overwritten(self):
        source, migration = deployment.freeze_source(self.s3, self.ddb, "state", "audit")
        deployment.import_source(self.ddb, "state", "audit", source, migration)
        before = copy.deepcopy(self.ddb.tables)
        bad = dict(migration, id="another-migration")
        with self.assertRaises(RuntimeError):
            deployment.import_source(self.ddb, "state", "audit", source, bad)
        self.assertEqual(self.ddb.tables, before)

    def test_configuration_preserves_auth_and_creates_phase2_backup(self):
        import tomllib
        root = Path(self.temp.name)
        secrets = root / ".streamlit" / "secrets.toml"
        secrets.parent.mkdir()
        original = '[auth]\nbackend="s3"\nallow_registration=true\n[moderation]\nbackend="s3"\n'
        secrets.write_text(original)
        with patch.object(deployment, "ROOT", root):
            deployment.activate_config("state", "audit")
        config = tomllib.loads(secrets.read_text())
        self.assertEqual(config["auth"]["backend"], "s3")
        self.assertTrue(config["auth"]["allow_registration"])
        self.assertEqual(config["moderation"]["backend"], "dynamodb")
        self.assertEqual(secrets.with_name("secrets.toml.phase3.bak").read_text(), original)

    def test_provisioning_retries_new_table_backup_initialization(self):
        from unittest.mock import Mock
        from fake_dynamo import DynamoError
        client = Mock()
        client.describe_table.return_value = {"Table": {"TableArn": "test-arn", "TableStatus": "ACTIVE",
            "DeletionProtectionEnabled": True, "KeySchema": [{"AttributeName": "record_id", "KeyType": "HASH"}]}}
        client.list_tags_of_resource.return_value = {"Tags": [{"Key": "Project", "Value": deployment.PROJECT},
            {"Key": "Purpose", "Value": "moderation-state"}]}
        client.update_continuous_backups.side_effect = [DynamoError("ContinuousBackupsUnavailableException"), {}]
        client.describe_continuous_backups.return_value = {"ContinuousBackupsDescription": {
            "PointInTimeRecoveryDescription": {"PointInTimeRecoveryStatus": "ENABLED"}}}
        with patch.object(deployment.time, "sleep", return_value=None):
            deployment.provision_table(client, "state")
        self.assertEqual(client.update_continuous_backups.call_count, 2)
