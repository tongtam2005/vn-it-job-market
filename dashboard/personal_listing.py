"""Read-only enrichment and pagination; no writes or per-card AWS requests."""
import math

import streamlit as st
from job_data import load_jobs

SUMMARY_FIELDS = ("title", "company", "location", "level", "salary_text")


def job_summary(job):
    return {field: value.strip()[:500] for field in SUMMARY_FIELDS
            if isinstance(value := job.get(field), str) and value.strip()}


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
    needle = st.text_input("Tìm theo vị trí, công ty hoặc địa điểm", key=f"{kind}_search").strip().casefold()
    rows = []
    for job_id, record in records.items():
        summary = catalog.get(job_id, record.get("job_summary", {}))
        if not isinstance(summary, dict):
            summary = {}
        if needle and needle not in " ".join([job_id] + [str(v) for v in summary.values()]).casefold():
            continue
        rows.append((job_id, record, summary, job_id in deleted,
                     available and job_id not in catalog))
    if kind == "applications":
        from ui_labels import APPLICATION_STATUS_LABELS
        choice = st.selectbox("Lọc trạng thái", ["ALL", *APPLICATION_STATUS_LABELS],
            format_func=lambda value: "Tất cả" if value == "ALL" else APPLICATION_STATUS_LABELS[value],
            key="applications_filter")
        if choice != "ALL":
            rows = [row for row in rows if row[1]["status"] == choice]
    date_field = "saved_at" if kind == "saved" else "applied_at"
    rows.sort(key=lambda row: row[1][date_field], reverse=True)
    if not rows:
        st.info("Không có việc làm phù hợp với bộ lọc.")
        return []
    pages = max(1, math.ceil(len(rows) / 10))
    key = f"{kind}_page"
    # Clamp after search/filter/deletion, before constructing the widget.
    if st.session_state.get(key, 1) > pages:
        st.session_state[key] = 1
    page = st.selectbox("Trang", list(range(1, pages + 1)), key=key)
    st.caption(f"{len(rows)} việc làm · Trang {page}/{pages}")
    return rows[(page - 1) * 10:page * 10]


def render_summary(job_id, summary, deleted, unavailable):
    st.write(summary.get("title") or f"Việc làm {job_id}")
    details = [summary.get(field) for field in ("company", "location", "level") if summary.get(field)]
    if details:
        st.caption(" · ".join(details))
    if summary.get("salary_text"):
        st.caption(f"Mức lương: {summary['salary_text']}")
    if deleted:
        st.caption("Tin đã được gỡ; thông tin đã lưu được giữ trong lịch sử của bạn.")
    elif unavailable:
        st.caption("Tin không còn trong danh sách đang tuyển. Thông tin dưới đây là bản đã lưu nếu có.")
