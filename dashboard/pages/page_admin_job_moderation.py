"""ADMIN Job Management — Side-by-Side Asymmetric Moderation & 6-Month Retention Console."""
import pandas as pd
import streamlit as st

from auth.auth_session_login import require_role
from core.core_render_request_cache import profiled
from datasource.datasource_jobs_athena_query import load_job_catalog, load_jobs, load_skills
from datasource.datasource_local_clean_json import read_json
from datasource.datasource_system_status_read import clear_status
from moderation.moderation_deleted_ids_cache import display_deleted_ids
from moderation.moderation_job_delete_restore import JobAdminService, REASONS
from moderation.moderation_store_local_json import ModerationError, get_moderation_store as ModerationStore
from services.service_expired_retention import (
    RETENTION_DAYS,
    hidden_expired_ids,
    hide_expired_jobs,
    inspect_expired_retention,
    run_manual_retention_check,
    unhide_expired_jobs,
)
from ui.ui_labels_vietnamese import DELETE_REASON_LABELS, JOB_STATUS_LABELS, display_frame, message_vi
from utils.ui import (
    render_job_card,
    render_kpi_card,
    render_section_header,
)


def refresh_after_change(message):
    load_job_catalog.clear()
    load_jobs.clear()
    load_skills.clear()
    clear_status()
    read_json.clear()
    st.session_state._moderation_notice = message
    st.session_state.pop("_audit_cursor", None)
    st.session_state.pop("_audit_cursor_stack", None)
    st.rerun()


def clear_delete_confirmation():
    st.session_state.pop("_admin_delete_pending", None)


def clear_expired_cleanup_confirmation():
    st.session_state.pop("_admin_expired_cleanup_pending", None)


@st.dialog("Xác nhận xóa mềm việc làm", on_dismiss=clear_delete_confirmation)
def confirm_delete(job):
    require_role("ADMIN")
    st.warning("Việc làm sẽ bị ẩn khỏi giao diện công khai. Dữ liệu gốc và lịch sử kiểm duyệt vẫn được bảo toàn.")
    render_job_card(
        title=job.get("title", ""),
        company=job.get("company", ""),
        location=job.get("location", ""),
        status=job.get("status", "ACTIVE"),
        timestamp_text=job.get("job_id", ""),
    )
    with st.form("confirm_delete_job"):
        reason = st.selectbox("Lý do kiểm duyệt", ("Chọn lý do",) + REASONS, format_func=DELETE_REASON_LABELS.get)
        details = st.text_area("Ghi chú bổ sung (bắt buộc nếu chọn Khác)", max_chars=500)
        confirmed = st.form_submit_button("XÁC NHẬN XÓA MỀM", type="primary")
    if confirmed:
        try:
            result = JobAdminService().delete_job(job["job_id"], reason, details)
        except (ValueError, PermissionError, ModerationError, RuntimeError) as error:
            st.error(message_vi(error))
        else:
            clear_delete_confirmation()
            message = "Đã xóa mềm việc làm và ghi nhận vào chuỗi nhật ký DynamoDB."
            if result.get("_projection_pending"):
                message += " Đang chờ đồng bộ bản chiếu sang Athena."
            refresh_after_change(message)
    if st.button("HỦY", key="cancel_delete_job", width="stretch"):
        clear_delete_confirmation()
        st.rerun()


@st.dialog("Dọn danh sách tin đã hết hạn", on_dismiss=clear_expired_cleanup_confirmation)
def confirm_expired_cleanup(expired_records):
    require_role("ADMIN")
    count = len(expired_records)
    st.warning(f"Xác nhận ẩn gọn **{count:,} bản ghi `EXPIRED`** khỏi bảng Quản lý việc làm.")
    st.markdown(
        f"- Toàn bộ tin **Đang hoạt động** được giữ nguyên.\n"
        f"- Trong tệp dữ liệu gốc và S3 Parquet, các bản ghi này tiếp tục được **lưu giữ đủ 6 tháng ({RETENTION_DAYS} ngày)** "
        f"trước khi hệ thống **tự động xóa vĩnh viễn**."
    )
    c1, c2 = st.columns(2)
    with c1:
        if st.button("XÁC NHẬN DỌN DANH SÁCH", type="primary", width="stretch", key="confirm_hide_expired_btn"):
            try:
                hidden_now = hide_expired_jobs(expired_records)
            except Exception as error:
                st.error(message_vi(error))
            else:
                clear_expired_cleanup_confirmation()
                refresh_after_change(
                    f"Đã dọn {hidden_now:,} tin hết hạn khỏi bảng Quản lý "
                    f"(tự động xóa cứng khỏi dữ liệu sau {RETENTION_DAYS} ngày)."
                )
    with c2:
        if st.button("HỦY", width="stretch", key="cancel_hide_expired_btn"):
            clear_expired_cleanup_confirmation()
            st.rerun()


def clear_restore_confirmation():
    st.session_state.pop("_admin_restore_pending", None)


@st.dialog("Khôi phục bản ghi việc làm", on_dismiss=clear_restore_confirmation)
def confirm_restore(job):
    require_role("ADMIN")
    render_job_card(
        title=job.get("title", ""),
        company=job.get("company", ""),
        location=job.get("location", ""),
        status="DELETED",
        timestamp_text=job.get("job_id", ""),
    )
    st.caption("Sau khi khôi phục, việc làm sẽ hiển thị trở lại nếu trạng thái nguồn vẫn là ACTIVE.")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("XÁC NHẬN KHÔI PHỤC", key="confirm_restore_job", type="primary", width="stretch"):
            try:
                result = JobAdminService().restore_job(job["job_id"])
            except (ValueError, PermissionError, ModerationError, RuntimeError) as error:
                st.error(message_vi(error))
            else:
                clear_restore_confirmation()
                message = "Đã khôi phục việc làm và cập nhật nhật ký kiểm duyệt."
                if result["status"] != "ACTIVE":
                    message += f" (Trạng thái nguồn hiện tại: {JOB_STATUS_LABELS.get(result['status'], result['status'])})."
                refresh_after_change(message)
    with c2:
        if st.button("HỦY", key="cancel_restore_job", width="stretch"):
            clear_restore_confirmation()
            st.rerun()


def expired_retention_section():
    require_role("ADMIN")
    report = inspect_expired_retention(RETENTION_DAYS)

    m1, m2, m3, m4 = st.columns(4, gap="medium")
    with m1:
        render_kpi_card("Tổng tin hết hạn lưu kho", f"{report['total_expired']:,}", icon="database", accent="amber")
    with m2:
        render_kpi_card("Đã ẩn khỏi bảng chính", f"{report['hidden_count']:,}", icon="layers", accent="indigo")
    with m3:
        render_kpi_card("Đang hiện ở bảng chính", f"{report['visible_count']:,}", icon="radar", accent="cyan")
    with m4:
        render_kpi_card(
            f"Đến hạn xóa cứng (≥ {report['retention_days']}d)",
            f"{report['due_count']:,}",
            icon="trash",
            accent="rose" if report["due_count"] > 0 else "emerald",
        )

    with st.container(border=True, key="hud_panel_retention"):
        last_check = report.get("last_check") or {}
        check_note = (
            f"LAST AUTO-CHECK // {last_check['checked_at']} · PURGED: {last_check.get('purged_count', 0):,}"
            if last_check.get("checked_at")
            else "AUTO-CHECK // DAILY & ON PIPELINE RUN"
        )
        render_section_header(
            f"Kho lưu trữ vòng đời 6 tháng ({report['retention_days']} ngày)",
            check_note,
            badge="RETENTION POLICY",
            icon="clock",
        )

        b1, b2 = st.columns(2)
        with b1:
            if st.button(
                f"KIỂM TRA & XÓA CỨNG TIN QUÁ 6 THÁNG ({report['due_count']:,} ĐẾN HẠN)",
                type="primary" if report["due_count"] > 0 else "secondary",
                width="stretch",
                key="btn_manual_retention_purge",
            ):
                try:
                    summary = run_manual_retention_check(RETENTION_DAYS)
                except Exception as error:
                    st.error(message_vi(error))
                else:
                    purged = int(summary.get("purged_count", 0))
                    if purged > 0:
                        refresh_after_change(f"Đã xóa vĩnh viễn {purged:,} tin quá 6 tháng khỏi dữ liệu & S3/Athena.")
                    else:
                        st.info(f"Đã kiểm tra lúc {summary.get('checked_at')}: Chưa có bản ghi nào vượt ngưỡng {RETENTION_DAYS} ngày.")
        with b2:
            if report["hidden_count"] > 0:
                if st.button(
                    f"HIỆN LẠI {report['hidden_count']:,} TIN HẾT HẠN VÀO BẢNG CHÍNH",
                    width="stretch",
                    key="btn_unhide_all_expired",
                ):
                    restored = unhide_expired_jobs(None)
                    refresh_after_change(f"Đã hiện lại {restored:,} tin hết hạn trong bảng Quản lý việc làm.")

        if not report["rows"]:
            st.info("Kho hiện không có bản ghi hết hạn nào.")
            return

        df = pd.DataFrame(report["rows"])[
            ["title", "company", "location", "expired_date", "age_days", "days_left", "purge_date", "ui_state", "job_id"]
        ].rename(
            columns={
                "title": "Vị trí tuyển dụng",
                "company": "Doanh nghiệp",
                "location": "Địa điểm",
                "expired_date": "Ngày hết hạn",
                "age_days": "Đã qua (ngày)",
                "days_left": "Còn lại (ngày)",
                "purge_date": "Ngày tự xóa cứng",
                "ui_state": "Trạng thái bảng",
                "job_id": "Mã việc làm",
            }
        )
        st.dataframe(df, hide_index=True, use_container_width=True, height=420)


def deleted_jobs_section():
    require_role("ADMIN")
    records = JobAdminService().get_deleted_jobs()
    with st.container(border=True, key="hud_panel_deleted_jobs"):
        render_section_header(
            "Kho lưu trữ bản ghi đã xóa mềm (Tombstones)",
            "Đồng bộ giao dịch hai chiều giữa Amazon DynamoDB và Athena Views",
            badge=f"{len(records):,} DELETED",
            icon="trash",
        )
        if not records:
            st.info("Không có bản ghi nào đang bị xóa mềm.")
            return
        records.sort(key=lambda record: record["deleted_at"], reverse=True)
        frame = pd.DataFrame(records)
        st.dataframe(
            display_frame(frame[["job_id", "title", "company", "location", "status", "deleted_at", "deleted_by", "reason", "details"]]),
            hide_index=True,
            use_container_width=True,
        )
        sel_c1, sel_c2 = st.columns([3, 1])
        with sel_c1:
            selected = st.selectbox(
                "Chọn bản ghi cần khôi phục",
                records,
                format_func=lambda job: f"{job['title']} — {job['company']} — {job['job_id']}",
                key="deleted_job_selection",
            )
        with sel_c2:
            st.write("")
            if st.button("KHÔI PHỤC BẢN GHI", type="primary", key="restore_job", width="stretch"):
                clear_delete_confirmation()
                clear_expired_cleanup_confirmation()
                st.session_state._admin_restore_pending = dict(selected)


@profiled("page.job_management")
def job_management():
    require_role("ADMIN")
    render_section_header(
        "Trung tâm kiểm duyệt & Vòng đời việc làm",
        "Kiểm soát hiển thị tin tuyển dụng trên DynamoDB/Athena và tự động thu hồi dữ liệu quá hạn 6 tháng",
        badge="ADMIN // MODERATION",
        icon="shield",
    )

    service = JobAdminService()
    notice = st.session_state.pop("_moderation_notice", None)
    if notice:
        st.success(notice)

    toolbar_c1, toolbar_c2 = st.columns([3.4, 1])
    with toolbar_c1:
        section = st.radio(
            "Phân hệ quản trị",
            ["Quản lý việc làm", "Tin hết hạn (Lưu 6 tháng)", "Việc làm đã xóa", "Nhật ký thao tác"],
            horizontal=True,
            key="admin_jobs_section",
            label_visibility="collapsed",
        )
    with toolbar_c2:
        if hasattr(service.store, "sync_projection"):
            if st.button("↻ ĐỒNG BỘ ATHENA", key="sync_moderation_projection", width="stretch"):
                try:
                    service.synchronize_projection()
                except (ModerationError, PermissionError, ValueError) as error:
                    st.error(message_vi(error))
                else:
                    refresh_after_change("Đã đồng bộ bản chiếu DynamoDB sang Amazon S3 / Athena.")

    try:
        if section == "Quản lý việc làm":
            catalog = load_job_catalog()
            deleted_ids = display_deleted_ids(ModerationStore(), catalog["job_id"].tolist())
            catalog = catalog[~catalog["job_id"].isin(deleted_ids)].copy()

            hidden_exp_ids = hidden_expired_ids()
            hidden_mask = (catalog["status"] == "EXPIRED") & (catalog["job_id"].isin(hidden_exp_ids))
            hidden_in_catalog_count = int(hidden_mask.sum())
            catalog = catalog[~hidden_mask].copy()

            active_visible = int((catalog["status"] == "ACTIVE").sum())
            visible_expired = catalog[catalog["status"] == "EXPIRED"]

            k1, k2, k3 = st.columns(3, gap="medium")
            with k1:
                render_kpi_card("Tin đang hoạt động", f"{active_visible:,}", icon="check", accent="emerald")
            with k2:
                render_kpi_card("Tin hết hạn trên bảng", f"{len(visible_expired):,}", icon="clock", accent="amber")
            with k3:
                render_kpi_card("Đã xóa mềm / Đã ẩn gọn", f"{len(deleted_ids) + hidden_in_catalog_count:,}", icon="layers", accent="indigo")

            if not visible_expired.empty:
                with st.container(border=True, key="hud_panel_expired_banner"):
                    exp_col1, exp_col2 = st.columns([2.4, 1])
                    with exp_col1:
                        st.markdown(
                            f"Phát hiện **{len(visible_expired):,} tin `EXPIRED`** trong danh mục hiện hành. "
                            f"Bấm nút bên phải để ẩn gọn khỏi bảng quản lý (dữ liệu gốc vẫn lưu đủ {RETENTION_DAYS} ngày trước khi tự động xóa cứng)."
                        )
                    with exp_col2:
                        if st.button(
                            f"XÓA TIN ĐÃ HẾT HẠN ({len(visible_expired):,})",
                            type="primary",
                            width="stretch",
                            key="btn_cleanup_expired_jobs",
                        ):
                            clear_delete_confirmation()
                            clear_restore_confirmation()
                            st.session_state._admin_expired_cleanup_pending = visible_expired.to_dict("records")

            # Filter Control Bar Card
            with st.container(border=True, key="hud_panel_mod_filters"):
                filters = st.columns([2.2, 1, 1, 1, 0.6])
                keyword = filters[0].text_input("Từ khóa truy vấn", placeholder="Vị trí, công ty hoặc mã ID...", key="admin_job_search")
                locations = filters[1].multiselect(
                    "Địa điểm", sorted(catalog["location"].dropna().unique()), key="admin_job_location", placeholder="Tất cả"
                )
                statuses = filters[2].multiselect(
                    "Trạng thái",
                    sorted(catalog["status"].dropna().unique()),
                    key="admin_job_status",
                    format_func=JOB_STATUS_LABELS.get,
                    placeholder="Tất cả",
                )
                companies = filters[3].multiselect(
                    "Công ty", sorted(catalog["company"].dropna().unique()), key="admin_job_company", placeholder="Tất cả"
                )
                with filters[4]:
                    st.write("")
                    if st.button("↻", key="reload_admin_jobs", help="Tải lại danh mục từ Athena", width="stretch"):
                        load_job_catalog.clear()
                        st.rerun()

                if keyword:
                    match = (
                        catalog["title"].fillna("").str.contains(keyword, case=False, regex=False)
                        | catalog["company"].fillna("").str.contains(keyword, case=False, regex=False)
                        | catalog["job_id"].fillna("").str.contains(keyword, case=False, regex=False)
                    )
                    catalog = catalog[match]
                for column, values in (("location", locations), ("status", statuses), ("company", companies)):
                    if values:
                        catalog = catalog[catalog[column].isin(values)]

            if catalog.empty:
                st.info("Không có bản ghi nào khớp với tham số lọc.")
            else:
                # Asymmetric [7 : 5] Split: Catalog Data Terminal (Left) + Moderation Inspector Console (Right)
                grid_left, grid_right = st.columns([7, 5], gap="medium")

                with grid_left, st.container(border=True, key="hud_panel_mod_table"):
                    render_section_header(
                        "Danh mục tin tuyển dụng",
                        "Dữ liệu trực tuyến từ bảng itviec_current_jobs",
                        badge=f"{len(catalog):,} MATCHED",
                        icon="terminal",
                    )
                    st.dataframe(
                        display_frame(catalog[["title", "company", "location", "status", "job_id"]]),
                        hide_index=True,
                        use_container_width=True,
                        height=410,
                    )

                with grid_right, st.container(border=True, key="hud_panel_mod_action"):
                    render_section_header(
                        "Bảng điều khiển kiểm duyệt",
                        "Chọn mục tiêu để thanh tra hoặc thực thi xóa mềm",
                        badge="ACTION NODE",
                        icon="shield",
                    )
                    records = catalog.to_dict("records")
                    selected = st.selectbox(
                        "Mục tiêu kiểm duyệt",
                        records,
                        format_func=lambda job: f"{job['title']} — {job['company']} ({job['job_id'][-8:]})",
                        key="admin_job_selection",
                    )
                    render_job_card(
                        title=selected.get("title", ""),
                        company=selected.get("company", ""),
                        location=selected.get("location", ""),
                        status=selected.get("status", "ACTIVE"),
                        status_label=JOB_STATUS_LABELS.get(selected.get("status"), selected.get("status")),
                        timestamp_text=selected.get("job_id", ""),
                    )
                    st.caption("Thao tác xóa mềm được ghi nhận giao dịch ACID trên DynamoDB và có thể khôi phục bất kỳ lúc nào.")
                    if st.button("THỰC THI XÓA MỀM VIỆC LÀM", type="primary", key="delete_job_start", width="stretch"):
                        clear_restore_confirmation()
                        clear_expired_cleanup_confirmation()
                        st.session_state._admin_delete_pending = dict(selected)

        elif section == "Tin hết hạn (Lưu 6 tháng)":
            expired_retention_section()
        elif section == "Việc làm đã xóa":
            deleted_jobs_section()
        elif section == "Nhật ký thao tác":
            with st.container(border=True, key="hud_panel_audit_log"):
                render_section_header("Chuỗi nhật ký kiểm duyệt (Immutable Audit Log)", "Truy xuất phân trang từ DynamoDB", icon="terminal")
                cursor = st.session_state.get("_audit_cursor")
                page = JobAdminService().get_audit_page(limit=50, cursor=cursor)
                st.dataframe(display_frame(pd.DataFrame(page["records"])), hide_index=True, use_container_width=True)
                stack = st.session_state.get("_audit_cursor_stack", [])
                previous, following = st.columns(2)
                if previous.button("← TRANG TRƯỚC", disabled=not stack, width="stretch"):
                    st.session_state._audit_cursor = stack[-1]
                    st.session_state._audit_cursor_stack = stack[:-1]
                    st.rerun()
                if following.button("TRANG TIẾP →", disabled=page["next_cursor"] is None, width="stretch"):
                    st.session_state._audit_cursor_stack = stack + [cursor]
                    st.session_state._audit_cursor = page["next_cursor"]
                    st.rerun()
    except (ValueError, PermissionError, ModerationError, RuntimeError) as error:
        st.error(message_vi(error))
    except Exception:
        st.error("Không tải được danh sách từ Athena. Kiểm tra kết nối AWS rồi thử lại.")

    pending = st.session_state.get("_admin_delete_pending")
    if pending:
        confirm_delete(pending)
    elif st.session_state.get("_admin_restore_pending"):
        confirm_restore(st.session_state._admin_restore_pending)
    elif st.session_state.get("_admin_expired_cleanup_pending"):
        confirm_expired_cleanup(st.session_state._admin_expired_cleanup_pending)
