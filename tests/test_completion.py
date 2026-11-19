"""Offline acceptance checks: network fixtures, fake S3 and temporary data only."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import os
import types
import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "collectors"))
sys.path.insert(0, str(ROOT / "dashboard"))
from crawl_support import URLCheckpoint, canonical_url, session
import discover_itviec_jobs as discovery
from operations import enqueue


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


state = module("completion_state", "deploy/ec2/pipeline_state.py")
backup = module("completion_backup", "deploy/ec2/backup_data.py")
worker = module("completion_worker", "deploy/ec2/operations_worker.py")
sync = module("completion_sync", "processors/sync_itviec_current.py")
runner = module("completion_runner", "deploy/ec2/run_pipeline.py")


class CrawlTests(unittest.TestCase):
    def test_canonical_url_and_foreign_host(self):
        self.assertEqual(canonical_url("https://itviec.com/it-jobs/a/?ref=abc#x"), "https://itviec.com/it-jobs/a")
        for url in ("https://itviec.com.evil/it-jobs/a", "http://itviec.com/it-jobs/a", "https://itviec.com/about"):
            with self.assertRaises(ValueError):
                canonical_url(url)

    def test_missing_schema_is_not_empty_last_page(self):
        with self.assertRaises(ValueError):
            discovery.extract_job_urls("<html>Temporary problem</html>")
        self.assertEqual(discovery.extract_job_urls('<script type="application/ld+json">{"@type":"ItemList","itemListElement":[]}</script>'), [])

    def test_network_retry_does_not_retry_blocks(self):
        with session() as client:
            retry = client.get_adapter("https://").max_retries
            self.assertEqual(retry.total, 2)
            self.assertNotIn(403, retry.status_forcelist)
            self.assertNotIn(429, retry.status_forcelist)
            self.assertFalse(retry.respect_retry_after_header)

    def test_discovery_past_33_pages_and_loop_rejection(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(discovery, "OUTPUT_DIR", Path(folder)), patch.object(discovery.time, "sleep"), \
                 patch.object(discovery, "discover_page", side_effect=lambda s, p: ([f"https://itviec.com/it-jobs/{p}"] if p <= 35 else [], None)):
                discovery.main()
            result = json.loads(next(Path(folder).glob("*.json")).read_text())
            self.assertTrue(result["coverage_checked"])
            self.assertEqual(result["total_unique_jobs"], 35)
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(discovery, "OUTPUT_DIR", Path(folder)), patch.object(discovery.time, "sleep"), \
                 patch.object(discovery, "discover_page", return_value=(["https://itviec.com/it-jobs/repeated"], None)):
                discovery.main()
            result = json.loads(next(Path(folder).glob("*.json")).read_text())
            self.assertFalse(result["coverage_checked"])
            self.assertEqual(result["failed_pages"][0]["error"], "REPEATED_PAGE")

    def test_resume_ttl_and_discovery_isolation(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "discovery.json"
            source.write_text('{"job_urls":["a"]}')
            point = URLCheckpoint(source, Path(folder) / "cache", clock=lambda: 100)
            point.record("a", {"job_id": "one"})
            self.assertEqual(URLCheckpoint(source, Path(folder)/"cache", clock=lambda: 200).get("a"), {"job_id": "one"})
            self.assertIsNone(URLCheckpoint(source, Path(folder)/"cache", clock=lambda: 22000).get("a"))
            source.write_text('{"job_urls":["b"]}')
            self.assertIsNone(URLCheckpoint(source, Path(folder)/"cache", clock=lambda: 200).get("a"))

    def test_expiry_requires_explicit_unambiguous_source_deadline(self):
        now = datetime(2026, 11, 2, 12, tzinfo=timezone.utc)
        self.assertTrue(sync.deadline_passed("2026-11-01", now))
        for value in (None, "unknown", "2026-11-02", "2026-11-03", "2026-11-01T12:00:00"):
            self.assertFalse(sync.deadline_passed(value, now))


class CommitTests(unittest.TestCase):
    def fixture(self, folder, publish=False):
        root = Path(folder)
        staging = root / "data/runs/run1/staged"
        for name in ("current/itviec/current_jobs.json", "analytics/itviec/current_jobs.parquet"):
            path = staging/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"new")
            target = root/"data"/name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"old")
        journal = state.prepare(root, staging, "run1", publish, "bucket", "key", "old-etag")
        return root, staging, journal

    def test_stage_does_not_modify_current_and_replay_finishes(self):
        with tempfile.TemporaryDirectory() as folder:
            root, staging, journal = self.fixture(folder)
            target = root/"data/current/itviec/current_jobs.json"
            self.assertEqual(target.read_bytes(), b"old")
            self.assertTrue(state.recover(root))
            self.assertEqual(target.read_bytes(), b"new")
            self.assertFalse(state.recover(root))
            self.assertEqual((staging.parent/"backup/current/itviec/current_jobs.json").read_bytes(), b"old")

    def test_corrupted_stage_never_promotes(self):
        with tempfile.TemporaryDirectory() as folder:
            root, staging, journal = self.fixture(folder)
            (staging/"analytics/itviec/current_jobs.parquet").write_bytes(b"bad")
            with self.assertRaises(ValueError):
                state.recover(root)
            self.assertEqual((root/"data/current/itviec/current_jobs.json").read_bytes(), b"old")

    def test_s3_ambiguous_response_and_conflict(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as folder:
            root, staging, journal = self.fixture(folder, True)
            status_path = staging.parent/"status.json"
            status_path.write_text(json.dumps({"status": "FAILED", "error_type": "ConnectionError", "failed_stage": "PUBLISH"}))
            with self.assertRaises(RuntimeError):
                state.recover(root, SimpleNamespace(head_object=lambda **k: {"ETag": "another"}))
            self.assertTrue(state.recover(root, SimpleNamespace(head_object=lambda **k: {
                "ETag": "new", "Metadata": {"sha256": journal["sha256"], "run-id": "run1"}})))
            recovered = json.loads(status_path.read_text())
            self.assertEqual(recovered["status"], "SUCCEEDED")
            self.assertNotIn("error_type", recovered)

    def test_backup_restore_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            root, staging, journal = self.fixture(folder)
            archive = root/"backup.zip"
            count = backup.create(root, archive)
            self.assertEqual(backup.restore(archive, root/"restored"), count)
            self.assertEqual((root/"restored/data/current/itviec/current_jobs.json").read_bytes(), b"old")
            with self.assertRaises(ValueError):
                backup.restore(archive, root/"restored")

    def test_full_local_pipeline_staging_and_same_day_skip(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            current = root/"data/current/itviec/current_jobs.json"
            current.parent.mkdir(parents=True)
            current.write_text(json.dumps({"jobs": [{"job_id": "one", "title": "Old", "status": "ACTIVE"}]}))
            initial = current.read_bytes()
            invoked = []
            def execute(script, *args):
                invoked.append(script)
                raw = root/"data/raw/itviec"
                source = raw/"itviec_urls_fixture.json"
                if script.endswith("discover_itviec_jobs.py"):
                    source.write_text(json.dumps({"coverage_checked": True, "job_urls": ["https://itviec.com/it-jobs/one"]}))
                elif script.endswith("itviec_batch_collector.py"):
                    (raw/"batches/itviec_batch_001_fixture.json").write_text(json.dumps(dict(
                        batch_number=1, batch_complete=True, stopped_early=False, failed_count=0,
                        success_count=1, expected_count=1, discovery_file=str(source),
                        jobs=[dict(job_id="one", title="Senior Python", company="Example", status="ACTIVE")])) )
                else:
                    self.assertEqual(current.read_bytes(), initial, "Processing must not mutate canonical local data")
                    implementation = module("fixture_" + Path(script).stem, script)
                    implementation.main()
            fake_lock = types.SimpleNamespace(LOCK_EX=1, LOCK_NB=2, flock=lambda *a: None)
            original = Path.cwd()
            try:
                with patch.object(runner, "ROOT", root), patch.object(runner, "execute", execute), \
                     patch.dict(sys.modules, {"fcntl": fake_lock}), patch.dict(os.environ, {"PIPELINE_PUBLISH": "false"}):
                    runner.main()
                    self.assertEqual(json.loads(current.read_text())["jobs"][0]["title"], "Senior Python")
                    calls = len(invoked)
                    runner.main()
                    self.assertEqual(len(invoked), calls)
            finally:
                os.chdir(original)
            statuses = [json.loads(p.read_text()) for p in (root/"data/runs").glob("*/status.json")]
            self.assertEqual({s["status"] for s in statuses}, {"SUCCEEDED", "SKIPPED"})


class OperationsTests(unittest.TestCase):
    def test_allowlist_single_pending_and_fresh_authorization(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(PermissionError):
                enqueue(dict(role="USER"), "retry_pipeline", "test", folder)
            with self.assertRaises(PermissionError):
                enqueue(dict(role="ADMIN"), "rm -rf", "test", folder)
            enqueue(dict(role="ADMIN", username="admin"), "retry_pipeline", "test", folder)
            with self.assertRaises(ValueError):
                enqueue(dict(role="ADMIN", username="admin"), "retry_pipeline", "test", folder)
            request = json.loads((Path(folder)/"data/control/operations/pending.json").read_text())
            self.assertTrue(worker.authorized(request, {"admin": {"role": "ADMIN"}}))
            self.assertFalse(worker.authorized(request, {"admin": {"role": "USER"}}))
            self.assertFalse(worker.authorized(request, {"admin": {"role": "ADMIN", "enabled": False}}))
            self.assertFalse(worker.authorized(request, {"admin": {"role": "ADMIN"}}, datetime.now(timezone.utc)+timedelta(hours=1)))

    def test_bounded_retry_and_blocking_errors(self):
        now = datetime(2026, 11, 2, 8, tzinfo=timezone.utc)
        item = dict(day="2026-11-02", status="FAILED", started_at="2026-11-02T06:00:00+00:00",
                    finished_at="2026-11-02T07:00:00+00:00", retryable=True)
        self.assertTrue(worker.retry_allowed([item], now))
        self.assertFalse(worker.retry_allowed([item]*3, now))
        self.assertFalse(worker.retry_allowed([dict(item, retryable=False, error_type="ValueError")], now))
        self.assertFalse(worker.retry_allowed([dict(item, status="SUCCEEDED")], now))


if __name__ == "__main__":
    unittest.main()
