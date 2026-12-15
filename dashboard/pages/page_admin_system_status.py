"""ADMIN System Status & Telemetry Command Console (Asymmetric Bento Workspace)."""
from datetime import datetime
import os
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from auth.auth_session_login import require_role
from core.core_render_request_cache import profiled
from datasource.datasource_jobs_athena_query import load_job_catalog, load_jobs, load_skills
from datasource.datasource_local_clean_json import read_json
from datasource.datasource_system_status_read import clear_status, load_summary, object_info
from services.service_pipeline_crawl import (
    get_pipeline_state,
    list_recent_runs,
    read_pipeline_log_tail,
    start_crawl_pipeline,
    stop_crawl_pipeline,
)
from ui.ui_labels_vietnamese import (
    ERROR_LABELS,
    PIPELINE_STATUS_LABELS,
    STAGE_LABELS,
    display_frame,
    label,
)
from utils.ui import (
    render_health_card,
    render_kpi_card,
    render_section_header,
    render_status_badge,
)

AWS_REGION = "ap-southeast-1"
PARQUET_KEY = "analytics/itviec/current_jobs.parquet"
CLEAN_KEY = "clean/itviec/current_jobs_clean.json"
VIETNAM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

os.environ.setdefault("AWS_REGION", AWS_REGION)
os.environ.setdefault("AWS_DEFAULT_REGION", AWS_REGION)


def check_s3_object(key):
    return object_info(key)


def format_s3_time(dt):
    if dt is None:
        return "N/A"
    return dt.astimezone(VIETNAM_TZ).strftime("%d/%m/%Y %H:%M:%S")


def format_iso_vn(value):
    if not value:
        return "—"
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return str(value)
        return dt.astimezone(VIETNAM_TZ).strftime("%d/%m/%Y %H:%M:%S")
    except ValueError:
        return str(value)


def format_athena_time(value):
    if not value:
        return "N/A"
    dt = pd.to_datetime(value, utc=True, errors="coerce")
    if pd.isna(dt):
        return "N/A"
    return dt.tz_convert("Asia/Ho_Chi_Minh").strftime("%d/%m/%Y %H:%M:%S")


def clear_all_data_caches():
    clear_status()
    load_jobs.clear()
    load_skills.clear()
    load_job_catalog.clear()
    read_json.clear()


def _estimate_progress(status_doc):
    stage = (status_doc or {}).get("stage", "PREFLIGHT")
    if stage == "PREFLIGHT":
        return 0.05, "PREFLIGHT // Đang kiểm tra kết nối AWS S3..."
    if stage == "DISCOVERY":
        return 0.15, "DISCOVERY // Đang quét danh sách URL việc làm từ ITviec..."
    if stage == "CRAWL":
        total = max(1, int(status_doc.get("total_batches") or 1))
        done = min(total, int(status_doc.get("completed_batches") or 0))
        discovered = int(status_doc.get("discovered_urls") or 0)
        crawled = int(status_doc.get("crawled") or 0)
        return (
            min(0.85, 0.18 + 0.67 * (done / total)),
            f"CRAWLING // BATCH {done}/{total} ({crawled:,}/{discovered:,} RECORDS)...",
        )
    if stage == "SYNC_CURRENT":
        return 0.89, "SYNC // Đang hợp nhất bản ghi mới và kiểm tra hạn nộp..."
    if stage == "CLEAN":
        return 0.93, "CLEAN // Đang chuẩn hóa mức lương, kỹ năng, địa điểm..."
    if stage == "PARQUET":
        return 0.96, "PARQUET // Đang biên dịch tệp cột Apache Parquet..."
    if stage in ("PUBLISH", "COMMIT_LOCAL"):
        return 0.98, "PUBLISH // Đang đồng bộ lên Amazon S3 & Athena..."
    return 1.0, "COMPLETE // Đã hoàn tất."


def _mode_label(doc):
    pages = int((doc or {}).get("partial_pages") or 0)
    return f"QUICK ({pages}P)" if pages > 0 else "FULL SCAN"


@st.fragment(run_every="3s")
def _render_live_running_monitor():
    state = get_pipeline_state()
    if not state["running"]:
        watched = st.session_state.pop("_watched_pipeline_run", None)
        if watched:
            clear_all_data_caches()
            st.rerun(scope="app")
        return

    latest = state["latest"] or state["active"] or {}
    st.session_state["_watched_pipeline_run"] = latest.get("run_id", "running")
    progress_value, progress_text = _estimate_progress(latest)

    with st.container(border=True, key="hud_panel_live_crawl"):
        render_status_badge("RUNNING", label_text="ACQUISITION PIPELINE ACTIVE")
        st.caption("Tiến trình chạy nền độc lập — bạn có thể chuyển sang trang khác mà không làm gián đoạn luồng thu thập.")
        st.progress(progress_value, text=progress_text)

        m1, m2 = st.columns(2)
        stage_code = latest.get("stage", "PREFLIGHT")
        total_batches = latest.get("total_batches")
        completed_batches = latest.get("completed_batches", 0)
        crawled_count = latest.get("crawled", 0)
        discovered_count = latest.get("discovered_urls")

        with m1:
            render_kpi_card("Giai đoạn", label(stage_code, STAGE_LABELS), icon="cpu", accent="cyan")
        with m2:
            render_kpi_card(
                "Tiến độ thu thập",
                f"{crawled_count:,}/{discovered_count:,}" if discovered_count else f"{crawled_count:,}",
                delta=f"BATCH {completed_batches}/{total_batches}" if total_batches else "DISCOVERING",
                delta_tone="positive",
                icon="layers",
                accent="emerald",
            )

        c_stop, c_meta = st.columns([1, 2])
        with c_stop:
            if st.button("DỪNG THU THẬP", type="secondary", width="stretch", key="btn_stop_crawl"):
                stop_crawl_pipeline()
                st.session_state.pop("_watched_pipeline_run", None)
                clear_all_data_caches()
                st.rerun(scope="app")
        with c_meta:
            st.caption(f"RUN.ID: `{latest.get('run_id', '—')}` · STARTED: {format_iso_vn(latest.get('started_at'))}")

        log_tail = read_pipeline_log_tail(24)
        if log_tail:
            with st.expander("TELEMETRY STREAM // LIVE LOG (3S REFRESH)", expanded=True):
                st.code(log_tail, language="text")


def render_crawl_console():
    state = get_pipeline_state()
    if state["running"]:
        _render_live_running_monitor()
        return

    with st.container(border=True, key="hud_panel_crawl_console"):
        render_section_header(
            "Bảng điều khiển thu thập dữ liệu (ITviec Crawler)",
            "Kích hoạt thủ công — hợp nhất an toàn, làm sạch và đẩy thẳng lên S3 / Athena",
            badge="MANUAL TRIGGER",
            icon="radar",
        )
        mode_choice = st.radio(
            "Chế độ quét nguồn",
            options=["QUICK", "FULL"],
            format_func=lambda opt: (
                "CÀO NHANH TRANG MỚI NHẤT (~1–3 phút · lấy tin mới vừa đăng)"
                if opt == "QUICK"
                else "QUÉT TOÀN BỘ DANH MỤC ITVIEC (~25–30 phút · tất cả các trang)"
            ),
            horizontal=False,
            key="admin_crawl_mode",
        )

        c_opt1, c_opt2 = st.columns([1, 1.5])
        with c_opt1:
            if mode_choice == "QUICK":
                max_pages = int(
                    st.number_input(
                        "Số trang đầu (20 tin/trang)",
                        min_value=1,
                        max_value=30,
                        value=2,
                        step=1,
                        key="admin_crawl_pages",
                    )
                )
            else:
                max_pages = 0
                st.caption("SCOPE // ALL LISTING PAGES")

        with c_opt2:
            publish_s3 = st.checkbox(
                "Tự động xuất bản Parquet & Clean JSON lên AWS S3 / Athena",
                value=True,
                key="admin_crawl_publish_s3",
            )

        if st.button(
            "KHỞI CHẠY THU THẬP DỮ LIỆU MỚI",
            type="primary",
            width="stretch",
            key="btn_start_itviec_crawl",
        ):
            try:
                start_crawl_pipeline(max_pages=max_pages, publish_s3=publish_s3)
                st.session_state["_watched_pipeline_run"] = "starting"
                st.rerun()
            except Exception as exc:
                st.error(f"Không thể khởi chạy tiến trình thu thập: {exc}")

        latest = state["latest"]
        if isinstance(latest, dict):
            run_status = latest.get("status", "UNKNOWN")
            finished_vn = format_iso_vn(latest.get("finished_at") or latest.get("updated_at"))
            if run_status == "SUCCEEDED":
                st.caption(
                    f"LAST RUN [{finished_vn}] // SUCCEEDED · QUÉT: {latest.get('crawled', 0):,} · "
                    f"MỚI: +{int(latest.get('new_count') or 0):,} · CẬP NHẬT: {int(latest.get('updated_count') or 0):,} · "
                    f"KHO: {latest.get('current', 0):,}"
                )
            elif run_status == "FAILED":
                err_vi = label(latest.get("error_type", "Unknown"), ERROR_LABELS)
                stage_vi = label(latest.get("failed_stage") or latest.get("stage", ""), STAGE_LABELS)
                st.warning(f"Lần chạy gần nhất ({finished_vn}) dừng tại bước {stage_vi} ({err_vi}).")


@profiled("page.system_status")
def render_page():
    require_role("ADMIN")
    head_l, head_r = st.columns([4, 1])
    with head_l:
        render_section_header(
            "Trung tâm điều hành & Trạng thái hệ thống",
            "Điều phối luồng thu thập dữ liệu và giám sát hạ tầng đám mây AWS",
            badge="ADMIN // TELEMETRY",
            icon="terminal",
        )
    with head_r:
        if st.button("↻ LÀM MỚI TRẠNG THÁI", type="secondary", width="stretch"):
            clear_all_data_caches()
            st.rerun()

    try:
        with st.spinner("PROBING AWS INFRASTRUCTURE..."):
            summary = load_summary()
            parquet_info = check_s3_object(PARQUET_KEY)
            clean_info = check_s3_object(CLEAN_KEY)

        total_jobs = int(summary.iloc[0]["total_jobs"] or 0)
        total_companies = int(summary.iloc[0]["total_companies"] or 0)
        salary_jobs = int(summary.iloc[0]["salary_jobs"] or 0)
        last_seen_vn = format_athena_time(summary.iloc[0]["last_seen"])
    except Exception:
        st.error("Không thể kết nối tới AWS.")
        st.caption("Kiểm tra phiên đăng nhập AWS (`aws login`) trên máy cục bộ.")
        st.stop()

    # ------------------------------------------------------------------------
    # ROW 1: LIVE TELEMETRY KPI STRIP (4 EQUAL MODULES)
    # ------------------------------------------------------------------------
    c1, c2, c3, c4 = st.columns(4, gap="medium")
    with c1:
        render_kpi_card("Việc làm Active (Athena)", f"{total_jobs:,}", delta="ATHENA LINKED", delta_tone="positive", icon="briefcase", accent="cyan")
    with c2:
        render_kpi_card("Doanh nghiệp ghi nhận", f"{total_companies:,}", delta="VERIFIED", delta_tone="positive", icon="building", accent="indigo")
    with c3:
        render_kpi_card("Bản ghi có mức lương", f"{salary_jobs:,}", delta="NORMALIZED", delta_tone="positive", icon="dollar", accent="emerald")
    with c4:
        render_kpi_card(
            "S3 Analytics Object",
            f"{parquet_info['size'] / 1024:.1f} KB" if parquet_info["exists"] else "MISSING",
            delta="ONLINE" if parquet_info["exists"] else "OFFLINE",
            delta_tone="positive" if parquet_info["exists"] else "negative",
            icon="database",
            caption=f"Last seen: {last_seen_vn}",
            accent="emerald" if parquet_info["exists"] else "rose",
        )

    # ------------------------------------------------------------------------
    # ROW 2: ASYMMETRIC COMMAND BENTO (7 : 5 SPLIT)
    #   Left (Span 7): Crawler Command Console
    #   Right (Span 5): S3 Data Lake Artifacts & Run History
    # ------------------------------------------------------------------------
    cmd_left, cmd_right = st.columns([7, 5], gap="medium")

    with cmd_left:
        render_crawl_console()

    with cmd_right:
        with st.container(border=True, key="hud_panel_s3_objects"):
            render_section_header("Đối tượng lưu trữ Amazon S3", "Bucket: ap-southeast-1 · AES-256 SSE", badge="DATA LAKE", icon="database")
            s_a, s_b = st.columns(2)
            with s_a:
                render_status_badge("ONLINE" if parquet_info["exists"] else "ERROR", label_text="PARQUET ENGINE", size="sm")
                st.code(PARQUET_KEY, language="text")
                st.caption(f"SIZE: {parquet_info['size'] / 1024:.2f} KB\nSYNC: {format_s3_time(parquet_info['modified'])}")
            with s_b:
                render_status_badge("ONLINE" if clean_info["exists"] else "PENDING", label_text="CLEAN JSON", size="sm")
                st.code(CLEAN_KEY, language="text")
                st.caption(f"SIZE: {clean_info['size'] / 1024:.2f} KB\nSYNC: {format_s3_time(clean_info['modified'])}")

        recent_runs = list_recent_runs(5)
        if recent_runs:
            with st.container(border=True, key="hud_panel_recent_runs"):
                render_section_header("Nhật ký chạy Pipeline gần đây", "5 phiên thu thập mới nhất trên máy này", icon="clock")
                history_df = pd.DataFrame([
                    {
                        "RUN ID": str(item.get("run_id", "—"))[:15],
                        "MODE": _mode_label(item),
                        "STATUS": label(item.get("status", "UNKNOWN"), PIPELINE_STATUS_LABELS),
                        "NEW": f"+{item.get('new_count', 0)}" if item.get("new_count") is not None else "—",
                        "SYNCED": format_iso_vn(item.get("finished_at") or item.get("updated_at")),
                    }
                    for item in recent_runs
                ])
                st.dataframe(history_df, use_container_width=True, hide_index=True, height=215)

    # ------------------------------------------------------------------------
    # ROW 3: ASYMMETRIC INFRASTRUCTURE BENTO (5 : 7 SPLIT)
    #   Left (Span 5): 2x2 Cloud Node Matrix
    #   Right (Span 7): End-to-End ETL Pipeline Topology
    # ------------------------------------------------------------------------
    infra_left, infra_right = st.columns([5, 7], gap="medium")

    with infra_left, st.container(border=True, key="hud_panel_cloud_nodes"):
        render_section_header("Trạng thái các Node dịch vụ", "Kiểm tra kết nối thời gian thực", badge="4 NODES", icon="layers")
        n_r1_c1, n_r1_c2 = st.columns(2)
        with n_r1_c1:
            render_health_card("AMAZON S3", "Data Lake & User Store", "ONLINE" if parquet_info["exists"] else "ERROR")
        with n_r1_c2:
            render_health_card("AWS GLUE", "Data Catalog & Views", "CONFIGURED")
        st.write("")
        n_r2_c1, n_r2_c2 = st.columns(2)
        with n_r2_c1:
            render_health_card("AWS ATHENA", "Serverless SQL Engine", "ONLINE")
        with n_r2_c2:
            render_health_card("STREAMLIT HUD", "Telemetry Interface", "RUNNING")

    with infra_right, st.container(border=True, key="hud_panel_etl_topology"):
        render_section_header("Kiến trúc luồng dữ liệu (ETL Topology)", "Chuỗi xử lý từ nguồn thu thập tới truy vấn phân tích", badge="6 STAGES", icon="activity")
        pipeline_data = pd.DataFrame(
            {
                "Thứ tự": [1, 2, 3, 4, 5, 6],
                "Giai đoạn": [
                    "Nguồn thu thập",
                    "Chuẩn hóa & Làm sạch",
                    "Lưu trữ đám mây",
                    "Danh mục Schema",
                    "Động cơ truy vấn",
                    "Giao diện điều hành",
                ],
                "Công nghệ": [
                    "ITviec Collector",
                    "Python ETL",
                    "Amazon S3 Parquet",
                    "AWS Glue Catalog",
                    "Amazon Athena",
                    "Streamlit HUD",
                ],
                "Trạng thái": [
                    "READY",
                    "READY",
                    "ONLINE" if parquet_info["exists"] else "ERROR",
                    "CONFIGURED",
                    "ONLINE",
                    "RUNNING",
                ],
            }
        )
        st.dataframe(display_frame(pipeline_data), use_container_width=True, hide_index=True, height=255)


if __name__ == "__main__":
    render_page()
