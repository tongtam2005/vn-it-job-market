from datetime import date
from pathlib import Path
import sys
import unittest

import pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dashboard"))
from weekly_metrics import filter_jobs, period_counts, weekly_comparison, change_label


class WeeklyMetricsTests(unittest.TestCase):
    def test_all_weekly_kpis_use_only_their_own_posting_cohort(self):
        jobs = pd.DataFrame([
            dict(job_id="new1", posted_date="2026-11-01", company="ABC", salary_available=True),
            dict(job_id="new2", posted_date="2026-10-26", company="ABC", salary_available=False),
            dict(job_id="old", posted_date="2026-10-25", company="DEF", salary_available=True),
            dict(job_id="too-old", posted_date="2026-10-18", company="GHI", salary_available=True),
            dict(job_id="invalid", posted_date=None, company="GHI", salary_available=True),
            dict(job_id="future", posted_date="2026-11-02", company="GHI", salary_available=True)])
        skills = pd.DataFrame([dict(job_id=job, skill=skill) for job, skill in
            [("new1", "Python"), ("new1", "Python"), ("new2", "SQL"), ("old", "Java"), ("too-old", "C++"), ("future", "Go")]])
        before = jobs.copy(deep=True)
        result = weekly_comparison(jobs, skills, date(2026,11,1))
        self.assertEqual(result["current"], dict(jobs=2, companies=1, new_jobs=2, salary=1, skills=2))
        self.assertEqual(result["previous"], dict(jobs=1, companies=1, new_jobs=1, salary=1, skills=1))
        self.assertEqual(result["missing_dates"], 1)
        self.assertEqual(result["future_dates"], 1)
        pd.testing.assert_frame_equal(jobs, before)

    def test_weekly_dates_convert_timestamp_to_vietnam_and_handle_empty(self):
        frame = pd.DataFrame([dict(job_id="1", posted_date=pd.Timestamp("2026-10-25T18:00:00Z"))])
        result = weekly_comparison(frame, pd.DataFrame(), date(2026,11,1))
        self.assertEqual(result["current"]["jobs"], 1)
        result = weekly_comparison(pd.DataFrame(columns=["job_id", "posted_date"]), pd.DataFrame(), date(2026,11,1))
        self.assertEqual(result["current"]["jobs"], 0)
        self.assertEqual(result["previous"]["skills"], 0)

    def test_change_label_includes_absolute_difference_without_dividing_by_zero(self):
        self.assertEqual(change_label(110, 100, "tin"), "+10 tin (+10,0%)")
        self.assertEqual(change_label(80, 100, "tin"), "-20 tin (-20,0%)")
        self.assertEqual(change_label(0, 0, "tin"), "Không đổi · 0,0%")
        self.assertEqual(change_label(3, 0, "tin"), "+3 tin · Mới phát sinh")


    def test_seven_calendar_days_are_disjoint_and_exclude_future(self):
        days = ["2026-10-18", "2026-10-19", "2026-10-25", "2026-10-26", "2026-11-01", "2026-11-02"]
        jobs = pd.DataFrame([dict(job_id=str(i), posted_date=day, company="ABC", salary_available=True) for i, day in enumerate(days)])
        skills = pd.DataFrame([dict(job_id="0", skill="Python"), dict(job_id="1", skill="SQL")])
        self.assertEqual(period_counts(jobs, skills, date(2026,11,1))["new_jobs"], 2)
        self.assertEqual(period_counts(jobs, skills, date(2026,10,25))["new_jobs"], 2)

    def test_same_filters_apply_to_jobs_and_skills(self):
        records = [dict(job_id="1", title="Senior Python", company="ABC", location="Hà Nội", level="Senior",
                         experience="3 - 5 năm", salary_available=True, status="ACTIVE", skills=["Python", "SQL"]),
                         dict(job_id="2", title="Junior Java", company="DEF", location="Hồ Chí Minh", level="Junior",
                         experience="1 - 3 năm", salary_available=False, status="ACTIVE", skills=["Java"])]
        frame = pd.DataFrame(records)
        skills = pd.DataFrame([dict(job_id=row["job_id"], skill=skill) for row in records for skill in row["skills"]])
        selected = filter_jobs(frame, keyword="Python", level=["Senior"], location=["Hà Nội"], salary_only=True)
        counts = period_counts(selected, skills, date(2026,11,1))
        self.assertEqual(counts, dict(jobs=1, companies=1, new_jobs=0, salary=1, skills=2))
