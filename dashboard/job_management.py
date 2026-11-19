"""ADMIN pages: selection, confirmation, deleted jobs and audit history."""
import pandas as pd
import streamlit as st

from auth import require_role
from moderation_reads import display_deleted_ids
from render_context import profiled
from ui_labels import DELETE_REASON_LABELS, JOB_STATUS_LABELS, display_frame, message_vi
from job_admin_service import JobAdminService, REASONS
from job_data import load_job_catalog, load_jobs, load_skills
from moderation_store import ModerationError, get_moderation_store as ModerationStore


def refresh_after_change(message):
    load_job_catalog.clear()
    load_jobs.clear()
    load_skills.clear()
    st.session_state._moderation_notice = message
    st.session_state.pop("_audit_cursor", None)
    st.session_state.pop("_audit_cursor_stack", None)
    st.rerun()


def clear_delete_confirmation():
    st.session_state.pop("_admin_delete_pending", None)


@st.dialog("Xóa việc làm", on_dismiss=clear_delete_confirmation)
def confirm_delete(job):
    require_role("ADMIN")
    st.warning("Bạn có chắc chắn muốn xóa việc làm này khỏi hệ thống hiển thị? Dữ liệu gốc và lịch sử được giữ nguyên.")
    st.write("Vị trí tuyển dụng:", job["title"])
    st.write("Công ty:", job["company"])
    st.write("Mã việc làm:", job["job_id"])
    with st.form("confirm_delete_job"):
        reason = st.selectbox("Lý do xóa", ("Chọn lý do",) + REASONS, format_func=DELETE_REASON_LABELS.get)
        details = st.text_area("Ghi chú (bắt buộc nếu chọn Khác)", max_chars=500)
        confirmed = st.form_submit_button("Xác nhận xóa", type="primary")
    if confirmed:
        try:
            result = JobAdminService().delete_job(job["job_id"], reason, details)
        except (ValueError, PermissionError, ModerationError, RuntimeError) as error:
            st.error(message_vi(error))
        else:
            clear_delete_confirmation()
            message = "Đã xóa mềm việc làm và ghi nhật ký thao tác."
            if result.get("_projection_pending"):
                message += " DynamoDB đã lưu; dữ liệu Athena đang chờ đồng bộ và sẽ được thử lại tự động."
            refresh_after_change(message)
    if st.button("Hủy", key="cancel_delete_job"):
        clear_delete_confirmation()
        st.rerun()


def clear_restore_confirmation():
    st.session_state.pop("_admin_restore_pending", None)


@st.dialog("Khôi phục việc làm", on_dismiss=clear_restore_confirmation)
def confirm_restore(job):
    require_role("ADMIN")
    st.write("Bạn có chắc chắn muốn khôi phục việc làm này?")
    st.write("Vị trí tuyển dụng:", job["title"])
    st.write("Công ty:", job["company"])
    st.write("Mã việc làm:", job["job_id"])
    st.caption("Sau khi khôi phục, việc làm có thể xuất hiện lại trên tổng quan thị trường nếu vẫn đủ điều kiện hiển thị.")
    if st.button("Xác nhận khôi phục", key="confirm_restore_job", type="primary"):
        try:
            result = JobAdminService().restore_job(job["job_id"])
        except (ValueError, PermissionError, ModerationError, RuntimeError) as error:
            st.error(message_vi(error))
        else:
            clear_restore_confirmation()
            message = "Đã khôi phục việc làm và ghi nhật ký thao tác."
            if result.get("_projection_pending"):
                message += " DynamoDB đã lưu; dữ liệu Athena đang chờ đồng bộ và sẽ được thử lại tự động."
            if result["status"] != "ACTIVE":
                message += f" Trạng thái nguồn là {JOB_STATUS_LABELS.get(result['status'], result['status'])}; việc làm chưa xuất hiện trên tổng quan thị trường."
            refresh_after_change(message)
    if st.button("Hủy", key="cancel_restore_job"):
        clear_restore_confirmation()
        st.rerun()


def deleted_jobs_section():
    require_role("ADMIN")
    records = JobAdminService().get_deleted_jobs()
    if not records:
        st.info("Chưa có việc làm bị xóa.")
        return
    records.sort(key=lambda record: record["deleted_at"], reverse=True)
    frame = pd.DataFrame(records)
    st.dataframe(display_frame(frame[["job_id", "title", "company", "location", "status", "deleted_at", "deleted_by", "reason", "details"]]),
                 hide_index=True, use_container_width=True)
    selected = st.selectbox("Việc làm cần khôi phục", records,
                            format_func=lambda job: f"{job['title']} — {job['company']} — {job['job_id']}",
                            key="deleted_job_selection")
    st.write("Lý do:", DELETE_REASON_LABELS.get(selected["reason"], selected["reason"]), selected.get("details", ""))
    if st.button("Khôi phục việc làm", key="restore_job"):
        clear_delete_confirmation()
        st.session_state._admin_restore_pending = dict(selected)


@profiled("page.job_management")
def job_management():
    require_role("ADMIN")
    st.title("Quản lý việc làm")
    st.caption("Kiểm duyệt nội bộ — dữ liệu gốc và quy trình xử lý được giữ nguyên.")
    service = JobAdminService()
    if hasattr(service.store, "sync_projection"):
        if st.button("Đồng bộ dữ liệu Athena", key="sync_moderation_projection"):
            try:
                service.synchronize_projection()
            except (ModerationError, PermissionError, ValueError) as error:
                st.error(message_vi(error))
            else:
                refresh_after_change("Dữ liệu Athena đã được đồng bộ từ DynamoDB.")
    notice = st.session_state.pop("_moderation_notice", None)
    if notice:
        st.success(notice)
    section = st.radio("Nội dung quản trị", ["Quản lý việc làm", "Việc làm đã xóa", "Nhật ký thao tác"],
                       horizontal=True, key="admin_jobs_section", label_visibility="collapsed")
    try:
        if section == "Quản lý việc làm":
            if st.button("Tải lại danh sách", key="reload_admin_jobs"):
                load_job_catalog.clear()
            catalog = load_job_catalog()
            deleted_ids = display_deleted_ids(ModerationStore(), catalog["job_id"].tolist())
            catalog = catalog[~catalog["job_id"].isin(deleted_ids)].copy()
            filters = st.columns([2, 1, 1, 1])
            keyword = filters[0].text_input("Tìm vị trí, công ty hoặc mã việc làm", key="admin_job_search")
            locations = filters[1].multiselect("Địa điểm", sorted(catalog["location"].dropna().unique()), key="admin_job_location", placeholder="Tất cả địa điểm")
            statuses = filters[2].multiselect("Trạng thái", sorted(catalog["status"].dropna().unique()), key="admin_job_status", format_func=JOB_STATUS_LABELS.get, placeholder="Tất cả trạng thái")
            companies = filters[3].multiselect("Công ty", sorted(catalog["company"].dropna().unique()), key="admin_job_company", placeholder="Tất cả công ty")
            if keyword:
                match = (catalog["title"].fillna("").str.contains(keyword, case=False, regex=False)
                         | catalog["company"].fillna("").str.contains(keyword, case=False, regex=False)
                         | catalog["job_id"].fillna("").str.contains(keyword, case=False, regex=False))
                catalog = catalog[match]
            for column, values in (("location", locations), ("status", statuses), ("company", companies)):
                if values:
                    catalog = catalog[catalog[column].isin(values)]
            st.caption(f"{len(catalog):,} việc làm phù hợp")
            st.dataframe(display_frame(catalog[["title", "company", "location", "status", "job_id"]]), hide_index=True, use_container_width=True)
            if catalog.empty:
                st.info("Không có việc làm phù hợp.")
            else:
                records = catalog.to_dict("records")
                selected = st.selectbox("Chọn việc làm để xem hoặc xóa", records,
                    format_func=lambda job: f"{job['title']} — {job['company']} — {job['job_id']}", key="admin_job_selection")
                st.write("Vị trí:", selected["title"])
                st.write("Công ty:", selected["company"])
                st.write("Địa điểm:", selected["location"])
                st.write("Trạng thái nguồn:", JOB_STATUS_LABELS.get(selected["status"], selected["status"]))
                st.code(selected["job_id"])
                if st.button("Xóa việc làm…", type="primary", key="delete_job_start"):
                    clear_restore_confirmation()
                    st.session_state._admin_delete_pending = dict(selected)
        elif section == "Việc làm đã xóa":
            deleted_jobs_section()
        elif section == "Nhật ký thao tác":
            cursor = st.session_state.get("_audit_cursor")
            page = JobAdminService().get_audit_page(limit=50, cursor=cursor)
            st.dataframe(display_frame(pd.DataFrame(page["records"])), hide_index=True, use_container_width=True)
            stack = st.session_state.get("_audit_cursor_stack", [])
            previous, following = st.columns(2)
            if previous.button("Trang nhật ký trước", disabled=not stack):
                st.session_state._audit_cursor = stack[-1]
                st.session_state._audit_cursor_stack = stack[:-1]
                st.rerun()
            if following.button("Trang nhật ký tiếp", disabled=page["next_cursor"] is None):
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

