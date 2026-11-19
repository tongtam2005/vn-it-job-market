"""Data Quality invariants using isolated fixtures; no writes to project data."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from quality_analysis import inspect_quality, detail_rows, level_review, affected_count


class DataQualityTests(unittest.TestCase):
    def test_overview_counts_unique_affected_records_and_missing_schema(self):
        bad = dict(self.good(), title="", salary_min=3000, salary_max=1000)
        result = inspect_quality(pd.DataFrame([bad, dict(self.good(), job_id="2")]))
        self.assertEqual(affected_count(result, {"Ưu tiên cao"}), 1)
        self.assertEqual(affected_count(result), 2)  # Same URL affects both rows.
        self.assertEqual(result["metrics"]["duplicate_urls"], 1)
        partial = inspect_quality(pd.DataFrame([{"level": "Senior"}]))
        self.assertIsNone(affected_count(partial, {"Ưu tiên cao"}))

    def good(self):
        return dict(job_id="1", title="Senior Python Developer", company="ABC", location="Hà Nội", skills=["Python"],
                    salary_min=1000, salary_max=2000, level="Senior", experience="3 - 5 năm", status="ACTIVE", url="https://itviec.com/it-jobs/one")

    def test_duplicate_counts_excess_but_details_show_all_affected(self):
        data = pd.DataFrame([self.good(), self.good(), dict(self.good(), job_id="2")])
        result = inspect_quality(data)
        self.assertEqual(result["metrics"]["duplicate_ids"], 1)
        self.assertEqual(result["metrics"]["duplicate_urls"], 2)
        self.assertEqual(len(detail_rows(data, result, "Trùng dữ liệu")), 3)

    def test_missing_fields_are_na_and_missing_values_are_counted(self):
        frame = pd.DataFrame([dict(job_id="1", title=" "), dict(job_id="2", title=None)])
        result = inspect_quality(frame)
        self.assertEqual(result["metrics"]["missing_title"], 2)
        self.assertIsNone(result["metrics"]["missing_company"])
        self.assertIsNone(result["metrics"]["missing_skills"])
        self.assertIsNone(result["metrics"]["no_numeric_salary"])

    def test_diagnostics_do_not_modify_input_and_handle_empty_data(self):
        frame = pd.DataFrame([self.good()])
        before = frame.copy(deep=True)
        inspect_quality(frame)
        frame.loc[0, "title"] = None
        result = inspect_quality(frame)
        self.assertEqual(result["metrics"]["missing_title"], 1)
        self.assertEqual(before.loc[0,"title"], "Senior Python Developer")
        self.assertEqual(inspect_quality(frame.iloc[0:0])["total"], 0)

    def test_salary_unknown_location_and_status_checks(self):
        frame = pd.DataFrame([dict(self.good(), salary_min=3000, salary_max=1000, level="Không xác định", experience="Không xác định", status="BROKEN", location="https://example.com"),
                              dict(self.good(), job_id="2", salary_min=None, salary_max=None)])
        result = inspect_quality(frame)
        for key in ("reversed_salary", "invalid_salary", "unknown_level", "unknown_experience", "abnormal_location", "abnormal_status", "no_numeric_salary"):
            self.assertEqual(result["metrics"][key],1,key)

    def test_review_reuses_rule_and_never_modifies_current_or_prior(self):
        records = [dict(self.good(), title="Core Systems Center Director", level="Head")]
        before = deepcopy(records)
        report = {"normalization_drift": [{"job_id":"1", "stored":"Head", "predicted":"Director"}]}
        review = level_review(pd.DataFrame(records), [{"job_id":"1", "level_raw":""}], report)
        self.assertEqual(review.iloc[0]["level đề xuất"],"Director")
        self.assertEqual(review.iloc[0]["level hiện tại"],"Head")
        self.assertEqual(records,before)


if __name__ == "__main__":
    unittest.main()
