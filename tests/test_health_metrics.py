import importlib.util
from pathlib import Path
import tempfile
import json
from datetime import datetime, timezone
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("vnjob_health", ROOT / "deploy/ec2/health_metrics.py")
health = importlib.util.module_from_spec(spec)
spec.loader.exec_module(health)


class HealthTests(unittest.TestCase):
    def test_only_successful_publication_resets_staleness(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, status, published, stamp in [
                ("a", "SUCCEEDED", True, "2026-10-30T00:00:00+00:00"),
                ("b", "SUCCEEDED", False, "2026-11-01T00:00:00+00:00"),
                ("c", "FAILED", True, "2026-11-01T00:00:00+00:00")]:
                target = root / "data/runs" / name / "status.json"
                target.parent.mkdir(parents=True)
                target.write_text(json.dumps(dict(status=status, published=published, finished_at=stamp)))
            metrics = health.collect(root, datetime(2026,11,1,tzinfo=timezone.utc))
            self.assertEqual(metrics["HoursSincePublication"],48)

    def test_missing_history_is_stale(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(health.collect(Path(folder))["HoursSincePublication"],9999)
