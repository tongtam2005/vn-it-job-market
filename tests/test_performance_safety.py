"""Offline cache coalescing, CAS, client recovery, revocation and redacted profiling."""
import importlib
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from render_context import begin_render, end_render, fresh_reads, profiled, metrics
from s3_store import S3Store, StorageError
from test_s3_store import FakeS3
import test_auth


class CountingS3(FakeS3):
    def __init__(self):
        super().__init__()
        self.gets = 0
    def get_object(self, **kwargs):
        self.gets += 1
        return super().get_object(**kwargs)


class ReadSafetyTests(unittest.TestCase):
    def setUp(self):
        self.client = CountingS3()
        self.store = S3Store(client=self.client)
        self.store.save("alice", "a")
        self.store.save("bob", "b")
        self.client.gets = 0
        begin_render()
    def tearDown(self):
        end_render()

    def test_single_render_reads_coalesce_but_users_and_copies_do_not_mix(self):
        first = self.store.state("alice")
        first["saved"].clear()
        self.assertIn("a", self.store.state("alice")["saved"])
        self.assertEqual(set(self.store.state("bob")["saved"]), {"b"})
        self.assertEqual(self.client.gets, 2)
        begin_render()
        self.store.state("alice")
        self.assertEqual(self.client.gets, 3)

    def test_write_invalidates_only_current_user_and_preserves_state(self):
        self.store.state("alice")
        self.store.state("bob")
        self.store.save_profile("alice", "Alice", "Bio")
        before = self.client.gets
        self.assertIn("b", self.store.state("bob")["saved"])
        self.assertEqual(self.client.gets, before)
        state = self.store.state("alice")
        self.assertEqual(state["profile"]["display_name"], "Alice")
        self.assertIn("a", state["saved"])

    def test_cas_conflict_retries_from_fresh_body_not_memoized_etag(self):
        self.store.state("alice")
        self.client.before_put = lambda: S3Store(client=self.client).save("alice", "concurrent")
        self.store.save("alice", "requested")
        self.assertEqual(set(self.store.state("alice")["saved"]), {"a", "concurrent", "requested"})

    def test_write_invalidates_same_object_through_another_client(self):
        other_client = types.SimpleNamespace(get_object=self.client.get_object, put_object=self.client.put_object)
        other = S3Store(client=other_client)
        other.state("alice")
        self.store.save_profile("alice", "New name", "")
        self.assertEqual(other.state("alice")["profile"]["display_name"], "New name")

    def test_errors_are_not_cached_and_new_render_does_not_reuse_stale_success(self):
        self.store.state("alice")
        begin_render()
        self.client.fail = True
        with self.assertRaises(StorageError):
            self.store.state("alice")
        self.client.fail = False
        self.assertIn("a", self.store.state("alice")["saved"])

    def test_failed_fresh_check_evicts_old_render_value(self):
        self.store.state("alice")
        self.client.fail = True
        with self.assertRaises(StorageError), fresh_reads():
            self.store.state("alice")
        with self.assertRaises(StorageError):
            self.store.state("alice")

    def test_missing_object_does_not_cache_one_callers_default_for_another(self):
        self.assertEqual(self.store.read("missing.json", {"first": 1})[0], {"first": 1})
        self.assertEqual(self.store.read("missing.json", {"second": 2})[0], {"second": 2})

    def test_profiling_never_logs_arguments_or_exception_message(self):
        @profiled("auth.test")
        def operation(password):
            raise ValueError(password)
        with patch.dict("os.environ", {"VNJOB_PROFILE": "1"}), \
             self.assertLogs("vnjob.performance", level="INFO") as output:
            with self.assertRaises(ValueError):
                operation("NEVER-LOG-MY-SECRET")
        self.assertNotIn("NEVER-LOG-MY-SECRET", "".join(output.output))
        self.assertEqual(metrics()["auth.test"]["errors"], 1)


class FreshAuthorizationTests(unittest.TestCase):
    setUpClass = classmethod(test_auth.AuthenticationTests.setUpClass.__func__)
    def setUp(self):
        test_auth.AuthenticationTests.setUp(self)
    def tearDown(self):
        end_render()
        test_auth.AuthenticationTests.tearDown(self)

    def test_revoked_admin_cannot_write_using_render_account_snapshot(self):
        from job_admin_service import JobAdminService
        from moderation_store import ModerationStore
        client = CountingS3()
        store = S3Store(client=client)
        store.create_account("admin", self.encoded, "admin@example.com", "ADMIN", bootstrap=True)
        self.st.secrets = {"auth": {"backend": "s3"}}
        with patch("user_storage.user_store", return_value=store), tempfile.TemporaryDirectory() as folder:
            self.assertTrue(self.auth.login("admin", self.password))
            begin_render()
            self.assertEqual(self.auth.current_user()["role"], "ADMIN")
            # An independent server changes the account; bypass this render's invalidator.
            key = store.prefix + "accounts.json"
            raw, etag = client.objects[key]
            data = json.loads(raw)
            data["accounts"]["admin"]["enabled"] = False
            client.put_object(Bucket=store.bucket, Key=key, Body=json.dumps(data).encode(),
                              IfMatch=etag, ServerSideEncryption="AES256")
            self.assertEqual(self.auth.current_user()["role"], "ADMIN")  # UI snapshot only
            control = ModerationStore(Path(folder) / "control.json")
            service = JobAdminService(control, lambda _: {"job_id": "job", "status": "ACTIVE"})
            with self.assertRaises(PermissionError):
                service.delete_job("job", "Spam")
            self.assertFalse(control.path.exists())
            self.assertFalse(self.st.session_state.logged_in)


class ClientRecoveryTests(unittest.TestCase):
    def test_missing_credentials_during_client_creation_do_not_poison_cache(self):
        import aws_clients
        class NoCredentialsError(Exception): pass
        attempts = []
        class Session:
            def __init__(self, **kwargs): pass
            def client(self, *args, **kwargs):
                attempts.append(1)
                if len(attempts) == 1:
                    raise NoCredentialsError()
                return types.SimpleNamespace(get_item=lambda **kwargs: {"ok": True})
        config = types.ModuleType("botocore.config")
        config.Config = lambda **kwargs: kwargs
        sdk = types.ModuleType("boto3")
        sdk.Session = Session
        with patch.dict(sys.modules, {"boto3": sdk, "botocore": types.ModuleType("botocore"), "botocore.config": config}):
            aws_clients.reset_clients()
            client = aws_clients.get_client("dynamodb", "creation-test")
            with self.assertRaises(NoCredentialsError): client.get_item()
            self.assertTrue(client.get_item()["ok"])
            self.assertEqual(len(attempts), 2)
            aws_clients.reset_clients()

    def test_expired_sdk_client_is_recreated_and_then_reused(self):
        import aws_clients
        class Expired(Exception):
            response = {"Error": {"Code": "ExpiredToken"}}
        creations = []
        class Raw:
            def __init__(self, fail): self.fail = fail
            def get_object(self, **kwargs):
                if self.fail: raise Expired()
                return {"ok": True}
        class Session:
            def __init__(self, **kwargs): pass
            def client(self, *args, **kwargs):
                raw = Raw(not creations)
                creations.append(raw)
                return raw
        config = types.ModuleType("botocore.config")
        config.Config = lambda **kwargs: kwargs
        sdk = types.ModuleType("boto3")
        sdk.Session = Session
        with patch.dict(sys.modules, {"boto3": sdk, "botocore": types.ModuleType("botocore"), "botocore.config": config}):
            aws_clients.reset_clients()
            client = aws_clients.get_client("s3", "test-region")
            with self.assertRaises(Expired): client.get_object()
            self.assertTrue(client.get_object()["ok"])
            self.assertTrue(client.get_object()["ok"])
            self.assertEqual(len(creations), 2)
            aws_clients.reset_clients()
