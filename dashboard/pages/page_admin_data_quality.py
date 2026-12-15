"""ADMIN-only Data Quality diagnostics styled with the Shared Design System."""
from datetime import datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from analytics.analytics_data_quality_check import affected_count, detail_rows, inspect_quality, level_review
from auth.auth_session_login import require_role
from core.core_render_request_cache import profiled
from core.core_time_vietnam_convert import latest_observation
from datasource.datasource_local_clean_json import local_document, local_jobs
from ui.ui_labels_vietnamese import display_frame
from utils.ui import render_kpi_card, render_quality_bar, render_section_header


def csv_bytes(frame):
    # Prevent spreadsheet formula execution when exporting untrusted source text.
    def safe(value):
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    return frame.map(safe).to_csv(index=False).encode("utf-8-sig")


def table_page(frame, key):
    if frame.empty:
        st.info("Không có tin được ghi nhận trong nhóm này.")
        return
    shown = display_frame(frame).copy()
    if "Liên kết" in shown:
        def source_url(value):
            try:
                parsed = urlsplit(value) if isinstance(value, str) else None
                return (
                    value
                    if parsed and parsed.scheme == "https" and parsed.netloc == "itviec.com" and parsed.path.startswith("/it-jobs/")
                    else None
                )
            except ValueError:
                return None

        shown["Liên kết"] = shown["Liên kết"].map(source_url)
    st.caption(f"**{len(frame):,}** tin · Cuộn bảng để xem chi tiết hoặc tải CSV đối chiếu.")
    st.dataframe(
        shown,
        hide_index=True,
        use_container_width=True,
        height=min(480, 44 + 35 * len(frame)),
        column_config={"Liên kết": st.column_config.LinkColumn("Tin gốc ITviec", display_text="Mở tin gốc ↗")},
    )
    st.download_button(
        "📥 Tải danh sách CSV",
        csv_bytes(shown),
        file_name=key + ".csv",
        mime="text/csv",
        key=key + "_download",
    )


@profiled("page.data_quality")
def data_quality():
    require_role("ADMIN")
    head_c1, head_c2 = st.columns([4, 1])
    with head_c1:
        render_section_header(
            "Chất lượng dữ liệu",
            "Phát hiện bất thường, đánh giá tỷ lệ chuẩn hóa và xuất danh sách đối chiếu trên toàn bộ kho dữ liệu sạch.",
            badge="ADMIN · QUALITY",
            icon="activity",
        )
    with head_c2:
        if st.button("↻ Đọc lại dữ liệu", key="quality_reload", width="stretch"):
            from datasource.datasource_local_clean_json import read_json
            read_json.clear()
            st.rerun()

    try:
        jobs = local_jobs().reset_index(drop=True)
    except Exception:
        st.error("Chưa đọc được dữ liệu sạch trên máy chạy ứng dụng (`data/clean/itviec/current_jobs_clean.json`).")
        return

    observed = latest_observation(jobs)
    observed_txt = "—" if pd.isna(observed) else observed.strftime("%d/%m/%Y %H:%M") + " (giờ VN)"
    if not pd.isna(observed) and pd.Timestamp.now(tz="Asia/Ho_Chi_Minh") - observed > pd.Timedelta(hours=30):
        st.warning(
            "Dữ liệu sạch trên máy này đã hơn 30 giờ chưa ghi nhận tin mới. "
            "Hãy bấm thu thập dữ liệu mới trong trang Trạng thái hệ thống trước khi dùng báo cáo."
        )
    if jobs.empty:
        st.info("Dataset đang rỗng. Chưa có cơ sở đánh giá chất lượng.")
        return

    result = inspect_quality(jobs)
    total = int(result["total"])
    high = affected_count(result, {"Ưu tiên cao"})
    any_affected = affected_count(result)

    checked_now = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%d/%m/%Y %H:%M:%S")
    st.caption(f"Nguồn: `data/clean/itviec/current_jobs_clean.json` · Ghi nhận gần nhất: **{observed_txt}** · Giờ đánh giá: **{checked_now}**")

    k1, k2, k3 = st.columns(3)
    with k1:
        render_kpi_card("Tổng số việc làm kiểm tra", f"{total:,}", icon="database", accent="cyan")
    with k2:
        render_kpi_card(
            "Tin cần ưu tiên kiểm tra",
            "—" if high is None else f"{high:,}",
            icon="shield",
            accent="rose" if high else "emerald",
        )
    with k3:
        render_kpi_card(
            "Tin có ghi chú đối chiếu",
            "—" if any_affected is None else f"{any_affected:,}",
            icon="radar",
            accent="amber" if any_affected else "emerald",
        )

    # Data-Quality Progress Bars
    p1, p2 = st.columns(2)
    with p1:
        clean_critical = total - int(high or 0) if high is not None else total
        render_quality_bar(
            "Tỷ lệ đạt chuẩn cốt lõi (không có cảnh báo ưu tiên cao)",
            clean_count=clean_critical,
            total_count=total,
            subtitle="Kiểm tra trường bắt buộc, trùng lặp, địa điểm, trạng thái và tính hợp lệ của mức lương.",
        )
    with p2:
        clean_overall = total - int(any_affected or 0) if any_affected is not None else total
        render_quality_bar(
            "Tỷ lệ đầy đủ toàn diện (gồm cả lương dạng số & số năm kinh nghiệm)",
            clean_count=clean_overall,
            total_count=total,
            subtitle="Một số tin tuyển dụng gốc trên ITviec để lương thỏa thuận ('You\\'ll love it') hoặc không ghi năm kinh nghiệm.",
        )

    if high:
        st.warning(f"Có **{high:,}** tin thuộc nhóm ưu tiên cao. Xem các bảng chi tiết bên dưới để đối chiếu.")
    elif high is None:
        st.warning("Thiếu trường nguồn để chạy các kiểm tra ưu tiên cao.")
    else:
        st.success("Không phát hiện vấn đề ưu tiên cao nào theo bộ quy tắc kiểm định hiện hành.")

    sections = [
        "Thiếu dữ liệu",
        "Trùng dữ liệu",
        "Level chưa xác định",
        "Salary bất thường",
        "Location bất thường",
        "Trạng thái bất thường",
        "Lương chưa công khai dạng số",
        "Kinh nghiệm chưa xác định",
        "Đối chiếu cấp bậc",
    ]
    names = {
        "Level chưa xác định": "Cấp bậc chưa xác định",
        "Salary bất thường": "Lương bất thường",
        "Location bất thường": "Địa điểm bất thường",
    }

    for index, section in enumerate(sections[:-1]):
        rows_df = detail_rows(jobs, result, section)
        with st.container(border=True, key=f"quality_card_{index}"):
            render_section_header(
                f"{index + 1}. {names.get(section, section)}",
                "Danh sách bản ghi liên quan để quản trị viên đối chiếu nhanh với tin gốc.",
                badge=f"{len(rows_df):,} tin",
            )
            table_page(rows_df, "quality_detail_" + str(index))

    with st.container(border=True, key="quality_card_level_review"):
        raw, report = [], None
        try:
            raw = local_document("data/current/itviec/current_jobs.json").get("jobs", [])
        except (OSError, ValueError):
            pass
        try:
            report = local_document("data/quality_review/summary.json")
        except (OSError, ValueError):
            pass
        reviewed = level_review(jobs, raw, report)
        render_section_header(
            "9. Đối chiếu cấp bậc (Level Review)",
            "Đề xuất đối chiếu chuẩn hóa cấp bậc (chỉ đọc, không tự động ghi đè dữ liệu gốc).",
            badge=f"{len(reviewed):,} mục",
        )
        if report:
            st.caption(
                f"Báo cáo trước ghi nhận {len(report.get('normalization_drift', []))} ứng viên "
                f"(thời điểm: {report.get('checked_at', 'không rõ')})."
            )
        table_page(reviewed, "quality_review")
