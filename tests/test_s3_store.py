"""Offline S3 tests with object version conditions and concurrent updates."""
import copy
import io
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from s3_store import S3Store, StorageError


class S3Error(Exception):
    def __init__(self, code):
        self.response = {"Error": {"Code": code}}


class FakeS3:
    def __init__(self):
        self.objects = {}
        self.revision = 0
        self.before_put = None
        self.fail = False

    def get_object(self, Bucket, Key):
        if self.fail:
            raise S3Error("AccessDenied")
        if Key not in self.objects:
            raise S3Error("NoSuchKey")
        body, etag = self.objects[Key]
        return {"Body": io.BytesIO(body), "ETag": etag}

    def put_object(self, **kwargs):
        if self.fail:
            raise S3Error("AccessDenied")
        if self.before_put:
            callback, self.before_put = self.before_put, None
            callback()
        key = kwargs["Key"]
        current = self.objects.get(key)
        if kwargs.get("IfNoneMatch") == "*" and current:
            raise S3Error("PreconditionFailed")
        if "IfMatch" in kwargs and (not current or current[1] != kwargs["IfMatch"]):
            raise S3Error("PreconditionFailed")
        assert kwargs["ServerSideEncryption"] == "AES256"
        self.revision += 1
        self.objects[key] = (kwargs["Body"], str(self.revision))


class S3StoreTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeS3()
        self.store = S3Store(client=self.client)

    def test_accounts_bootstrap_and_duplicate_creation(self):
        self.store.create_account("admin", "hash", "admin@example.com", "ADMIN", bootstrap=True)
        with self.assertRaises(ValueError):
            self.store.create_account("admin2", "hash", "a@example.com", "ADMIN", bootstrap=True)
        self.store.create_account("alice", "hash", "alice@example.com")
        with self.assertRaises(ValueError):
            self.store.create_account("alice", "hash", "alice@example.com")
        with self.assertRaises(ValueError):
            self.store.create_account("evil", "hash", "e@example.com", "ADMIN")
        self.assertEqual(self.store.accounts()["alice"]["role"], "USER")

    def test_data_persists_and_owners_are_isolated(self):
        self.store.save("alice", "job1")
        self.store.save("alice", "job1")
        self.store.unsave("bob", "job1")
        self.assertTrue(S3Store(client=self.client).is_saved("alice", "job1"))
        self.assertEqual(len(self.store.state("alice")["saved"]), 1)
        self.assertFalse(self.store.is_saved("bob", "job1"))
        application = self.store.apply("alice", "job1")
        self.store.update_status("alice", "job1", "INTERVIEW")
        repeated = self.store.apply("alice", "job1")
        self.assertEqual(application["application_id"], repeated["application_id"])
        self.assertEqual(application["applied_at"], repeated["applied_at"])
        self.assertEqual(repeated["status"], "INTERVIEW")
        self.assertIsNone(self.store.application("bob", "job1"))
        self.store.save_profile("alice", "Alice", "Developer")
        self.assertEqual(self.store.state("alice")["profile"]["display_name"], "Alice")
        self.assertEqual(self.store.state("bob")["profile"], {})
        self.assertTrue(all(key.startswith("users/") for key in self.client.objects))

    def test_concurrent_first_write_preserves_both_jobs(self):
        self.client.before_put = lambda: self.store.save("alice", "job2")
        self.store.save("alice", "job1")
        self.assertEqual(set(self.store.state("alice")["saved"]), {"job1", "job2"})

    def test_concurrent_update_preserves_profile_and_saved_jobs(self):
        self.store.save("alice", "job1")
        self.client.before_put = lambda: self.store.save_profile("alice", "Alice", "New profile")
        self.store.save("alice", "job2")
        data = self.store.state("alice")
        self.assertEqual(set(data["saved"]), {"job1", "job2"})
        self.assertEqual(data["profile"]["bio"], "New profile")

    def test_missing_differs_from_access_denied(self):
        self.assertEqual(self.store.accounts(), {})
        self.client.fail = True
        with self.assertRaises(StorageError):
            self.store.accounts()
        with self.assertRaises(StorageError):
            self.store.save("alice", "job1")

    def test_status_validation_and_missing_application(self):
        for status in ("ADMIN", "APPLIED"):
            with self.assertRaises(ValueError):
                self.store.update_status("alice", "missing", status)


if __name__ == "__main__":
    unittest.main()
