import importlib.util
import tempfile
import unittest
import json
import types
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("ec2_pipeline", Path(__file__).resolve().parents[1] / "deploy/ec2/run_pipeline.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


class EC2PipelineValidationTests(unittest.TestCase):
    def test_discovery_refuses_empty_partial_duplicate_and_foreign_urls(self):
        for data in ({"job_urls": []}, {"job_urls": ["https://itviec.com/a"], "failed_pages": [2]},
                     {"job_urls": ["https://itviec.com/a"] * 2}, {"job_urls": ["https://example.com/a"]}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                runner.validate_discovery(data)

    def test_batch_requires_complete_counts_and_matching_discovery(self):
        discovery = Path("discovery.json")
        good = dict(batch_number=1, batch_complete=True, stopped_early=False, failed_count=0,
                    success_count=2, expected_count=2, discovery_file=str(discovery),
                    jobs=[{"job_id": "one"}, {"job_id": "two"}])
        self.assertEqual(len(runner.validate_batch(good, 1, 2, discovery)), 2)
        for change in ({"batch_complete": False}, {"failed_count": 1}, {"stopped_early": True},
                       {"discovery_file": "old.json"}, {"jobs": [{"job_id": "one"}] * 2}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                runner.validate_batch(dict(good, **change), 1, 2, discovery)

    def test_old_output_is_never_accepted_as_new(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.json"
            path.write_text("{}")
            with self.assertRaises(ValueError):
                runner.new_file(Path(folder), "*.json", {path})
            with patch.object(runner, "execute"), self.assertRaises(ValueError):
                runner.execute_output("ignored", path)

    def test_partial_batch_never_mutates_current_or_reaches_processing(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            current = root / "data/current/itviec/current_jobs.json"
            current.parent.mkdir(parents=True)
            current.write_text('{"jobs": [{"job_id": "existing"}]}')
            before = current.read_bytes()
            invoked = []
            def execute(script, *args):
                invoked.append(script)
                raw = root / "data/raw/itviec"
                discovery = raw / "itviec_urls_new.json"
                if script.endswith("discover_itviec_jobs.py"):
                    discovery.write_text(json.dumps({"coverage_checked": True, "job_urls": ["https://itviec.com/it-jobs/test"]}))
                elif script.endswith("itviec_batch_collector.py"):
                    (raw / "batches/itviec_batch_001_new.json").write_text(json.dumps({
                        "batch_number": 1, "batch_complete": False, "stopped_early": True,
                        "expected_count": 1, "success_count": 0, "failed_count": 1,
                        "discovery_file": str(discovery), "jobs": []}))
                else:
                    self.fail("Processing must not run for partial batches")
            fake_lock = types.SimpleNamespace(LOCK_EX=1, LOCK_NB=2, flock=lambda *args: None)
            with patch.object(runner, "ROOT", root), patch.object(runner, "execute", execute), \
                 patch.dict("sys.modules", {"fcntl": fake_lock}), \
                 patch.dict("os.environ", {"PIPELINE_PUBLISH": "false"}):
                # main changes working directory; restore it before temp cleanup.
                import os
                previous = Path.cwd()
                try:
                    with self.assertRaises(ValueError):
                        runner.main()
                finally:
                    os.chdir(previous)
            self.assertEqual(current.read_bytes(), before)
            statuses = list((root / "data/runs").glob("*/status.json"))
            self.assertEqual(len(statuses), 1)
            self.assertEqual(json.loads(statuses[0].read_text())["status"], "FAILED")


if __name__ == "__main__":
    unittest.main()
