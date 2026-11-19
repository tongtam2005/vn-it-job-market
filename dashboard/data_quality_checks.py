"""Pure checks over supplied records, with no automatic repair or AWS access."""
from collections import Counter
from numbers import Real


def quality_summary(jobs):
    ids = [job.get("job_id") for job in jobs]
    salary = [j for j in jobs if j.get("salary_available") is True]
    def numeric(value):
        return isinstance(value, Real) and not isinstance(value, bool) and value == value
    invalid_salary = sum(
        (numeric(j.get("salary_min")) and j["salary_min"] < 0)
        or (numeric(j.get("salary_max")) and j["salary_max"] < 0)
        or (numeric(j.get("salary_min")) and numeric(j.get("salary_max")) and j["salary_min"] > j["salary_max"])
        for j in jobs)
    return {
        "total": len(jobs), "duplicate_ids": len(ids) - len(set(ids)),
        "unknown_levels": sum(not j.get("level") or j.get("level") == "Không xác định" for j in jobs),
        "salary_available": len(salary), "invalid_salary_ranges": invalid_salary,
        "multiple_locations": sum("|" in str(j.get("location", "")) for j in jobs),
        "salary_units": dict(Counter(f"{j.get('currency') or '?'} / {j.get('salary_unit') or '?'}" for j in salary)),
        "missing": {field: sum(j.get(field) is None or str(j.get(field)).strip() == "" for j in jobs)
                    for field in ("job_id", "title", "company", "location", "url")},
    }
