"""Pure quality diagnostics. Missing schema is N/A, never fabricated zero counts."""
import math
from functools import lru_cache
import importlib.util
from pathlib import Path

import pandas as pd
from datasource.datasource_local_clean_json import skill_values

LABELS = {"duplicate_ids": "Trùng job_id (bản ghi dư)", "duplicate_urls": "Trùng URL (bản ghi dư)",
          "missing_job_id": "Thiếu mã việc làm", "missing_title": "Thiếu Vị trí tuyển dụng",
          "missing_company": "Thiếu công ty", "missing_location": "Thiếu địa điểm",
          "missing_skills": "Thiếu kỹ năng", "no_numeric_salary": "Không có lương dạng số",
          "unknown_level": "Cấp bậc chưa xác định", "unknown_experience": "Kinh nghiệm chưa xác định",
          "invalid_salary": "Lương bất thường", "reversed_salary": "salary_min lớn hơn salary_max",
          "abnormal_status": "Trạng thái ngoài ACTIVE/EXPIRED", "abnormal_location": "Địa điểm bất thường"}

# Guidance for reviewing diagnostic findings.
PRIORITIES = {'duplicate_ids': 'Ưu tiên cao', 'duplicate_urls': 'Cần kiểm tra', 'missing_job_id': 'Ưu tiên cao', 'missing_title': 'Ưu tiên cao', 'missing_company': 'Ưu tiên cao', 'missing_location': 'Cần kiểm tra', 'missing_skills': 'Cần kiểm tra', 'no_numeric_salary': 'Thông tin nguồn', 'unknown_level': 'Thông tin nguồn', 'unknown_experience': 'Thông tin nguồn', 'invalid_salary': 'Ưu tiên cao', 'abnormal_status': 'Ưu tiên cao', 'abnormal_location': 'Cần kiểm tra'}


def affected_count(result, priorities=None):
    selected = pd.Series(False, index=range(result["total"]))
    available = False
    for key, priority in PRIORITIES.items():
        if priorities is not None and priority not in priorities:
            continue
        mask = result["masks"].get(key)
        if mask is not None:
            available = True
            selected |= mask
    return int(selected.sum()) if available else None


def missing(series):
    return series.isna() | series.fillna("").astype(str).str.strip().eq("")


def inspect_quality(frame):
    frame = frame.reset_index(drop=True)
    masks, metrics = {}, {}
    for field in ("job_id", "title", "company", "location"):
        key = "missing_" + field
        masks[key] = missing(frame[field]) if field in frame else None
    for field, key in (("job_id", "duplicate_ids"), ("url", "duplicate_urls")):
        if field in frame:
            values = frame[field].fillna("").astype(str).str.strip()
            valid = ~missing(frame[field])
            masks[key] = valid & values.duplicated(keep=False)
            metrics[key] = int((valid & values.duplicated(keep="first")).sum())
        else:
            masks[key] = None
    masks["missing_skills"] = frame["skills"].map(lambda value: not skill_values(value)) if "skills" in frame else None
    for field, key in (("level", "unknown_level"), ("experience", "unknown_experience")):
        masks[key] = (missing(frame[field]) | frame[field].fillna("").astype(str).str.strip().eq("Không xác định")) if field in frame else None
    if {"salary_min", "salary_max"}.issubset(frame.columns):
        low = pd.to_numeric(frame["salary_min"], errors="coerce")
        high = pd.to_numeric(frame["salary_max"], errors="coerce")
        finite_low = low.map(lambda value: pd.notna(value) and math.isfinite(value))
        finite_high = high.map(lambda value: pd.notna(value) and math.isfinite(value))
        masks["no_numeric_salary"] = ~(finite_low | finite_high)
        malformed = ((~missing(frame["salary_min"]) & ~finite_low) | (~missing(frame["salary_max"]) & ~finite_high))
        masks["reversed_salary"] = finite_low & finite_high & low.gt(high)
        masks["invalid_salary"] = malformed | low.lt(0) | high.lt(0) | masks["reversed_salary"]
    else:
        masks.update(no_numeric_salary=None, reversed_salary=None, invalid_salary=None)
    masks["abnormal_status"] = ~frame["status"].isin(["ACTIVE", "EXPIRED"]) if "status" in frame else None
    if "location" in frame:
        values = frame["location"].fillna("").astype(str).str.strip()
        masks["abnormal_location"] = missing(frame["location"]) | values.str.casefold().isin(["không xác định", "unknown", "n/a", "null"]) | values.str.contains(r"https?://|<[^>]+>|[\r\n]", regex=True)
    else:
        masks["abnormal_location"] = None
    for key, mask in masks.items():
        metrics.setdefault(key, None if mask is None else int(mask.sum()))
    return {"total": len(frame), "metrics": metrics, "masks": masks}


def detail_rows(frame, result, section):
    groups = {"Thiếu dữ liệu": ["missing_job_id", "missing_title", "missing_company", "missing_location", "missing_skills"],
              "Trùng dữ liệu": ["duplicate_ids", "duplicate_urls"], "Level chưa xác định": ["unknown_level"],
              "Salary bất thường": ["invalid_salary"], "Location bất thường": ["abnormal_location"],
              "Trạng thái bất thường": ["abnormal_status"],
              "Lương chưa công khai dạng số": ["no_numeric_salary"],
              "Kinh nghiệm chưa xác định": ["unknown_experience"]}
    frame = frame.reset_index(drop=True)
    selected = pd.Series(False, index=frame.index)
    reasons = [[] for _ in range(len(frame))]
    for key in groups[section]:
        mask = result["masks"].get(key)
        if mask is not None:
            selected |= mask
            for index in frame.index[mask]:
                reasons[index].append(LABELS[key])
    output = frame.loc[selected, [field for field in ("job_id", "title", "company", "location", "level", "experience", "salary_min", "salary_max", "url", "status") if field in frame]].copy()
    output["Vấn đề"] = ["; ".join(reasons[index]) for index in output.index]
    return output


def level_review(frame, raw_records=(), prior_report=None):
    # Reuse the existing normalizer; do not copy rules or persist its suggestions.
    normalize_level = _normalizer()
    raw = {row.get("job_id"): row for row in raw_records}
    previous = {row["job_id"]: row for row in (prior_report or {}).get("normalization_drift", [])}
    rows = []
    for job in frame.to_dict("records"):
        entry = raw.get(job.get("job_id"), {})
        level_raw = entry.get("level_raw", job.get("level_raw"))
        proposed = normalize_level(job.get("title", ""), level_raw)
        old = previous.get(job.get("job_id"))
        if ("level" in job and proposed != job.get("level")) or old:
            rows.append({"job_id": job.get("job_id"), "title": job.get("title"), "company": job.get("company"),
                         "level_raw": level_raw, "level hiện tại": job.get("level"), "level đề xuất": proposed,
                         "level trong báo cáo trước": old.get("stored") if old else None,
                         "Nguồn đối chiếu": "Báo cáo trước" if old else "Rule hiện tại",
                         "Trạng thái review": "Chưa có xác nhận review"})
    return pd.DataFrame(rows)


@lru_cache(maxsize=1)
def _normalizer():
    path = Path(__file__).resolve().parents[2] / "processors/clean_itviec.py"
    spec = importlib.util.spec_from_file_location("analytics_level_rules", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.normalize_level
