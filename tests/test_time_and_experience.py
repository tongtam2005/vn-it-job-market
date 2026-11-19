"""Vietnam date boundaries and explicit no-experience requirements."""
from pathlib import Path
import sys
import unittest
from datetime import date

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "dashboard"), str(ROOT / "collectors"), str(ROOT / "processors")]
from time_utils import vietnam_timestamps, latest_observation
from weekly_metrics import weekly_comparison
from extract_itviec_job import extract_experience
from clean_itviec import normalize_experience


class TimeAndExperienceTests(unittest.TestCase):
    def test_athena_naive_and_explicit_offsets_are_same_instant(self):
        result = vietnam_timestamps(pd.Series(["2026-11-16 08:43:51.000", "2026-11-16T15:43:51+07:00"]))
        self.assertEqual(result.iloc[0], result.iloc[1])
        self.assertEqual(result.iloc[0].hour, 15)

    def test_vietnam_midnight_and_weekly_anchor(self):
        jobs = pd.DataFrame({"job_id": ["a"], "posted_date": ["2026-11-17"], "last_seen": ["2026-11-16 17:01:00"]})
        stamp = latest_observation(jobs)
        self.assertEqual(stamp.date(), date(2026, 11, 17))
        report = weekly_comparison(jobs, pd.DataFrame(), stamp.date())
        self.assertEqual(report["current"]["jobs"], 1)
        self.assertEqual(report["end"], date(2026, 11, 17))

    def test_invalid_timestamps_remain_missing(self):
        result = vietnam_timestamps(pd.Series([None, "bad", "2026-11-16T16:59:59Z"]))
        self.assertEqual(int(result.isna().sum()), 2)
        self.assertEqual(result.iloc[2].day, 16)
        self.assertTrue(pd.isna(latest_observation(pd.DataFrame())))

    def test_no_requirement_is_explicit_and_unknown_is_preserved(self):
        for text in ["No requirements", " No experience required. ", "Không yêu cầu kinh nghiệm"]:
            raw, months = extract_experience({"experienceRequirements": text})
            self.assertEqual(months, 0)
            self.assertEqual(normalize_experience(months), "Không yêu cầu")
            self.assertEqual(normalize_experience(None, raw), "Không yêu cầu")
        self.assertEqual(normalize_experience(None, "Negotiable"), "Không xác định")
        self.assertEqual(extract_experience({})[1], None)
        self.assertEqual(normalize_experience(37), "3 - 5 năm")
