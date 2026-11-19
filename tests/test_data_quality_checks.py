import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from data_quality_checks import quality_summary


class QualityTests(unittest.TestCase):
    def test_quality_does_not_equate_unknown_level_with_wrong_prediction(self):
        result = quality_summary([dict(job_id="1", level="Không xác định", location="Hà Nội | Hồ Chí Minh",
                                       salary_min=200, salary_max=100)])
        self.assertEqual(result["unknown_levels"], 1)
        self.assertEqual(result["invalid_salary_ranges"], 1)
        self.assertEqual(result["multiple_locations"], 1)
        self.assertNotIn("accuracy", result)
