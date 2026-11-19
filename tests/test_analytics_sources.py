from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"dashboard"))
import analytics_sources as sources


class AnalyticsSourceTests(unittest.TestCase):
    def test_local_cache_uses_signature_and_does_not_reuse_stale_content(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            path=root/"dataset.json"
            path.write_text('{"jobs": []}',encoding="utf-8")
            with patch.object(sources,"ROOT",root):
                self.assertEqual(sources.local_document("dataset.json"),{"jobs":[]})
                path.write_text('{"jobs": [{"job_id":"new"}]}',encoding="utf-8")
                self.assertEqual(sources.local_document("dataset.json")["jobs"][0]["job_id"],"new")
