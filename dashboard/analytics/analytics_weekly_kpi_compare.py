"""Pure KPI calculations. Historical stock is never inferred from surviving jobs."""
import pandas as pd


def filter_jobs(jobs, keyword="", location=(), level=(), experience=(), company=(), salary_only=False):
    result = jobs.copy()
    if keyword:
        result = result[result["title"].fillna("").str.contains(keyword, case=False, regex=False)
                        | result["company"].fillna("").str.contains(keyword, case=False, regex=False)]
    for field, selected in (("location", location), ("level", level), ("experience", experience), ("company", company)):
        if selected:
            result = result[result[field].isin(selected)]
    if salary_only and "salary_available" in result:
        result = result[result["salary_available"].astype(str).str.lower().eq("true")]
    return result


def period_counts(jobs, skills, day):
    start = pd.Timestamp(day).normalize() - pd.Timedelta(days=6)
    end = start + pd.Timedelta(days=7)
    dates = pd.to_datetime(jobs.get("posted_date", pd.Series(index=jobs.index, dtype="datetime64[ns]")), errors="coerce")
    # posted_date is a calendar date, not a timestamp; remove zone only for comparison.
    if dates.dt.tz is not None:
        dates = dates.dt.tz_localize(None)
    ids = set(jobs["job_id"].dropna()) if "job_id" in jobs else set()
    selected_skills = skills[skills["job_id"].isin(ids)] if {"job_id", "skill"}.issubset(skills.columns) else pd.DataFrame()
    return {"jobs": len(jobs), "companies": jobs["company"].nunique() if "company" in jobs else 0,
            "new_jobs": int((dates.ge(start) & dates.lt(end)).sum()),
            "salary": int(jobs["salary_available"].astype(str).str.lower().eq("true").sum()) if "salary_available" in jobs else 0,
            "skills": selected_skills["skill"].nunique() if not selected_skills.empty else 0}


def weekly_comparison(jobs, skills, day):
    """Two disjoint posting-date cohorts from the same currently available jobs."""
    end = pd.Timestamp(day).normalize() + pd.Timedelta(days=1)
    start = end - pd.Timedelta(days=7)
    previous_start = start - pd.Timedelta(days=7)
    dates = pd.to_datetime(jobs.get("posted_date", pd.Series(index=jobs.index, dtype="datetime64[ns]")), errors="coerce")
    if dates.dt.tz is not None:
        dates = dates.dt.tz_convert("Asia/Ho_Chi_Minh").dt.tz_localize(None)
    current_jobs = jobs.loc[dates.ge(start) & dates.lt(end)]
    previous_jobs = jobs.loc[dates.ge(previous_start) & dates.lt(start)]
    return {"current": period_counts(current_jobs, skills, day),
            "previous": period_counts(previous_jobs, skills, start.date() - pd.Timedelta(days=1)),
            "start": start.date(), "end": (end - pd.Timedelta(days=1)).date(),
            "previous_start": previous_start.date(), "previous_end": (start - pd.Timedelta(days=1)).date(),
            "missing_dates": int(dates.isna().sum()), "future_dates": int(dates.ge(end).sum())}


def change_label(current, previous, unit):
    difference = current - previous
    if difference == 0:
        return "Không đổi · 0,0%"
    if previous == 0:
        return f"+{difference:,} {unit} · Mới phát sinh"
    percent = f"{difference / previous * 100:+.1f}%".replace(".", ",")
    return f"{difference:+,} {unit} ({percent})"
