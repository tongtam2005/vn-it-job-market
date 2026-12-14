"""Read-only enrichment, horizontal Job Card rendering, and pagination for Account pages."""
import math

import streamlit as st
from datasource.datasource_jobs_athena_query import load_jobs, load_skills
from utils.ui import render_job_card

SUMMARY_FIELDS = ("title", "company", "location", "level", "salary_text")


def job_summary(job):
    return {
        field: value.strip()[:500]
        for field in SUMMARY_FIELDS
        if isinstance(value := job.get(field), str) and value.strip()
    }


def _skills_by_job():
    try:
        skills_df = load_skills()
        if skills_df.empty or not {"job_id", "skill"}.issubset(skills_df.columns):
            return {}
        return (
            skills_df.dropna(subset=["job_id", "skill"])
            .groupby("job_id")["skill"]
            .apply(lambda s: list(dict.fromkeys(str(v).strip() for v in s if str(v).strip())))
            .to_dict()
        )
    except Exception:
        return {}


def list_records(records, deleted, kind):
    if not records:
        return []
    # One shared cached dataset, not one lookup per saved job.
    try:
        frame = load_jobs()
        catalog = {str(row["job_id"]): job_summary(row) for row in frame.to_dict("records")}
        available = True
    except Exception:
        catalog, available = {}, False
        st.warning("Chưa tải được thông tin việc làm mới nhất. Hiển thị thông tin đã lưu nếu có.")

    skills_map = _skills_by_job()

    with st.container(border=True, key=f"{kind}_filter_card"):
        if kind == "applications":
            from ui.ui_labels_vietnamese import APPLICATION_STATUS_LABELS
            f1, f2 = st.columns([2, 1])
            with f1:
                needle = st.text_input(
                    "Tìm theo vị trí, công ty, kỹ năng hoặc địa điểm",
                    placeholder="Nhập từ khóa tìm kiếm...",
                    key=f"{kind}_search",
                ).strip().casefold()
            with f2:
                choice = st.selectbox(
                    "Lọc trạng thái ứng tuyển",
                    ["ALL", *APPLICATION_STATUS_LABELS],
                    format_func=lambda value: "Tất cả trạng thái" if value == "ALL" else APPLICATION_STATUS_LABELS[value],
                    key="applications_filter",
                )
        else:
            needle = st.text_input(
                "Tìm theo vị trí, công ty, kỹ năng hoặc địa điểm",
                placeholder="Nhập từ khóa tìm kiếm...",
                key=f"{kind}_search",
            ).strip().casefold()
            choice = "ALL"

    rows = []
    for job_id, record in records.items():
        summary = dict(catalog.get(job_id, record.get("job_summary", {})) or {})
        job_skills = skills_map.get(job_id, [])
        if job_skills:
            summary["_skills"] = job_skills
        haystack = " ".join([job_id, *job_skills, *(str(v) for k, v in summary.items() if k != "_skills")]).casefold()
        if needle and needle not in haystack:
            continue
        rows.append((job_id, record, summary, job_id in deleted, available and job_id not in catalog))

    if kind == "applications" and choice != "ALL":
        rows = [row for row in rows if row[1]["status"] == choice]

    date_field = "saved_at" if kind == "saved" else "applied_at"
    rows.sort(key=lambda row: row[1][date_field], reverse=True)
    if not rows:
        st.info("Không có việc làm phù hợp với bộ lọc.")
        return []

    pages = max(1, math.ceil(len(rows) / 10))
    key = f"{kind}_page"
    if st.session_state.get(key, 1) > pages:
        st.session_state[key] = 1

    p_col1, p_col2 = st.columns([3, 1])
    with p_col1:
        st.caption(f"Hiển thị **{len(rows)}** việc làm · Trang **{st.session_state.get(key, 1)}/{pages}**")
    with p_col2:
        page = st.selectbox("Trang", list(range(1, pages + 1)), key=key, label_visibility="collapsed")

    return rows[(page - 1) * 10 : page * 10]


def render_summary(
    job_id,
    summary,
    deleted,
    unavailable,
    status="SAVED",
    status_label=None,
    timestamp_text="",
):
    notice = ""
    badge_status = status
    if deleted:
        notice = "Tin đã được gỡ khỏi hệ thống; bản lưu lịch sử cá nhân của bạn vẫn được giữ nguyên."
        if not status:
            badge_status = "DELETED"
    elif unavailable:
        notice = "Tin không còn trong danh sách đang tuyển. Hiển thị thông tin từ bản lưu của bạn."
        if not status:
            badge_status = "EXPIRED"

    render_job_card(
        title=summary.get("title") or f"Việc làm {job_id}",
        company=summary.get("company", ""),
        location=summary.get("location", ""),
        level=summary.get("level", ""),
        salary_text=summary.get("salary_text", ""),
        skills=summary.get("_skills", ()),
        status=badge_status,
        status_label=status_label,
        timestamp_text=timestamp_text,
        notice_text=notice,
    )
