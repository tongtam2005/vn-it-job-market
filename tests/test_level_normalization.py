"""Offline level inference: explicit evidence, English values, no dataset writes."""
import copy
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "level_cleaner", Path(__file__).resolve().parents[1] / "processors/clean_itviec.py")
cleaner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cleaner)


class LevelNormalizationTests(unittest.TestCase):
    def test_all_supported_levels_have_distinct_english_values(self):
        for level in ("Intern", "Fresher", "Junior", "Middle", "Senior", "Lead", "Principal",
                      "Architect", "Expert", "Manager", "Head", "Director", "Executive", "All levels"):
            with self.subTest(level=level):
                self.assertEqual(cleaner.normalize_level(level), level)

    def test_missing_categories_and_higher_priority_qualifiers(self):
        cases = {"Software Architect": "Architect", "Engineering Director": "Director",
                 "Senior Director of Engineering": "Director", "Principal Architect": "Principal",
                 "Chief Architect": "Executive", "Head of Engineering": "Head",
                 "Senior Team Lead": "Lead", "Sr/Expert Engineer": "Expert"}
        for title, expected in cases.items():
            with self.subTest(title=title):
                self.assertEqual(cleaner.normalize_level(title), expected)

    def test_punctuation_case_and_aliases(self):
        for title, expected in (("[Senior] Python Developer", "Senior"), ("Level:Junior", "Junior"),
                                ("Developer—Middle", "Middle"), ("SR. Developer", "Senior"),
                                ("mid/sr", "Senior"), ("Kiến trúc [Architect]", "Architect")):
            with self.subTest(title=title):
                self.assertEqual(cleaner.normalize_level(title), expected)

    def test_source_level_fallback_only_when_title_is_unclassified(self):
        self.assertEqual(cleaner.normalize_level("Python Developer", "Senior"), "Senior")
        self.assertEqual(cleaner.normalize_level(None, "Junior / Middle"), "Middle")
        self.assertEqual(cleaner.normalize_level("Developer", "All levels"), "All levels")
        self.assertEqual(cleaner.normalize_level("Senior Developer", "Junior"), "Senior")

    def test_no_evidence_remains_unknown_without_substring_guesses(self):
        for title in (None, "", "Python Developer", "Active Directory Engineer",
                      "Architectural tooling", "Headless browser developer", "Internals Engineer"):
            with self.subTest(title=title):
                self.assertEqual(cleaner.normalize_level(title), "Không xác định")
        for raw in (None, "", "Không xác định", "Staff", {}, 3):
            with self.subTest(raw=raw):
                self.assertEqual(cleaner.normalize_level("Developer", raw), "Không xác định")

    def test_clean_job_uses_raw_fallback_without_mutating_input_or_inferring_from_experience(self):
        job = {"job_id": "fixture", "title": "Python Developer", "level_raw": "Architect",
               "experience_months": 60, "status": "ACTIVE"}
        before = copy.deepcopy(job)
        shown = cleaner.clean_job(job)
        self.assertEqual(shown["level"], "Architect")
        self.assertEqual(job, before)
        job["level_raw"] = ""
        self.assertEqual(cleaner.clean_job(job)["level"], "Không xác định")


if __name__ == "__main__":
    unittest.main()
