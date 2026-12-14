"""Account & User Administration pages re-architected as HUD Command Workspaces."""
import streamlit as st

from auth.auth_session_login import require_role
from core.core_render_request_cache import profiled
from moderation.moderation_deleted_ids_cache import display_deleted_ids
from moderation.moderation_store_local_json import (
    ModerationError,
    get_moderation_store as ModerationStore,
    is_job_deleted,
)
from services.service_personal_profile import (
    create_user,
    personal_state,
    update_application,
    update_profile,
)
from storage.storage_s3_json_store import STATUSES, StorageError
from ui.ui_labels_vietnamese import APPLICATION_STATUS_LABELS, ROLE_LABELS, message_vi
from ui.ui_personal_job_list import list_records, render_summary
from utils.ui import render_kpi_card, render_section_header, render_status_badge


def open_job(job_id):
    if is_job_deleted(job_id):
        raise ValueError("Tin này đã được gỡ khỏi hệ thống.")
    st.session_state.selected_job_id = job_id
    st.session_state.pending_action = None
    st.switch_page("pages/page_market_overview.py")


@profiled("page.saved_jobs")
def saved_jobs():
    require_role("USER", "ADMIN")
    try:
        saved = personal_state()["saved"]
        deleted = display_deleted_ids(ModerationStore(), saved)
        render_section_header(
            "Kho việc làm đã đánh dấu",
            "Danh mục hồ sơ tuyển dụng được ghim theo dõi cá nhân trên S3",
            badge=f"{len(saved):,} BOOKMARKED",
            icon="bookmark",
        )
        if not saved:
            with st.container(border=True, key="hud_panel_saved_empty"):
                st.info("Chưa có bản ghi nào được lưu. Mở Tổng quan thị trường để ghim việc làm mục tiêu.")
            return

        for job_id, record, summary, removed, unavailable in list_records(saved, deleted, "saved"):
            with st.container(border=True, key=f"saved_card_{job_id}"):
                render_summary(
                    job_id,
                    summary,
                    removed,
                    unavailable,
                    status="DELETED" if removed else ("EXPIRED" if unavailable else "SAVED"),
                    status_label=None,
                    timestamp_text=f"SAVED // {str(record.get('saved_at', ''))[:19].replace('T', ' ')}",
                )
                left, right = st.columns([3, 1])
                if left.button(
                    "MỞ HỒ SƠ TRÊN MA TRẬN THỊ TRƯỜNG →",
                    key=f"saved_open_{job_id}",
                    type="primary",
                    width="stretch",
                    disabled=removed or unavailable,
                ):
                    open_job(job_id)
                if right.button(
                    "BỎ LƯU",
                    key=f"danger_saved_remove_{job_id}",
                    width="stretch",
                ):
                    from services.service_job_user_action import perform_action
                    perform_action("unsave", job_id)
                    st.rerun()
    except (StorageError, PermissionError, ModerationError, ValueError) as error:
        st.error(message_vi(error))


@profiled("page.applications")
def application_history():
    require_role("USER", "ADMIN")
    try:
        records = personal_state()["applications"]
        deleted = display_deleted_ids(ModerationStore(), records)
        render_section_header(
            "Nhật ký & Pipeline ứng tuyển",
            "Theo dõi trạng thái hồ sơ cá nhân theo thời gian thực (lưu trữ cô lập trên S3)",
            badge=f"{len(records):,} PIPELINE ITEMS",
            icon="send",
        )
        if not records:
            with st.container(border=True, key="hud_panel_apps_empty"):
                st.info("Chưa có hồ sơ ứng tuyển nào được ghi nhận.")
            return

        counts = {code: sum(1 for item in records.values() if item.get("status") == code) for code in STATUSES}
        s1, s2, s3, s4 = st.columns(4, gap="medium")
        with s1:
            render_kpi_card("Tổng hồ sơ ghi nhận", f"{len(records):,}", icon="send", accent="cyan")
        with s2:
            render_kpi_card("Giai đoạn phỏng vấn", f"{counts.get('INTERVIEW', 0):,}", icon="clock", accent="amber")
        with s3:
            render_kpi_card("Đã nhận Offer", f"{counts.get('ACCEPTED', 0):,}", icon="check", accent="emerald")
        with s4:
            render_kpi_card("Đã đóng / Từ chối", f"{counts.get('REJECTED', 0):,}", icon="layers", accent="indigo")

        for job_id, record, summary, removed, unavailable in list_records(records, deleted, "applications"):
            app_status = record["status"]
            with st.container(border=True, key=f"application_card_{job_id}"):
                render_summary(
                    job_id,
                    summary,
                    removed,
                    unavailable,
                    status=app_status,
                    status_label=APPLICATION_STATUS_LABELS.get(app_status, app_status),
                    timestamp_text=f"LOGGED // {str(record.get('applied_at', ''))[:19].replace('T', ' ')}",
                )
                c_form, c_open = st.columns([2.4, 1])
                with c_form:
                    with st.form(f"application_{record['application_id']}"):
                        f_sel, f_btn = st.columns([2, 1])
                        with f_sel:
                            new_status = st.selectbox(
                                "Cập nhật trạng thái",
                                STATUSES,
                                index=STATUSES.index(app_status),
                                format_func=APPLICATION_STATUS_LABELS.get,
                                label_visibility="collapsed",
                            )
                        with f_btn:
                            submitted = st.form_submit_button("CẬP NHẬT", type="primary", width="stretch")
                        if submitted:
                            update_application(job_id, new_status)
                            st.toast("Đã đồng bộ trạng thái ứng tuyển.")
                            st.rerun()
                with c_open:
                    if st.button(
                        "XEM TIN GỐC →",
                        key=f"application_open_{job_id}",
                        width="stretch",
                        disabled=removed or unavailable,
                    ):
                        open_job(job_id)
    except (StorageError, PermissionError, ValueError, ModerationError) as error:
        st.error(message_vi(error))


@profiled("page.profile")
def profile():
    user = require_role("USER", "ADMIN")
    render_section_header(
        "Định danh & Hồ sơ cá nhân",
        "Quản lý thông tin hồ sơ chuyên môn và thông số xác thực bảo mật",
        badge=f"ROLE // {user['role']}",
        icon="user",
    )
    # Asymmetric [4 : 8] Workspace Split
    col_ident, col_editor = st.columns([4, 8], gap="medium")

    with col_ident:
        with st.container(border=True, key="identity_node_card"):
            render_section_header("Thông số định danh", "Cấp phát bởi hệ thống IAM nội bộ", icon="shield")
            render_status_badge("ONLINE", label_text=ROLE_LABELS.get(user["role"], user["role"]))
            st.caption("USERNAME")
            st.code(user["username"], language="text")
            st.caption("EMAIL ENDPOINT")
            st.code(user["email"], language="text")
            st.caption("Quyền truy cập và định danh gốc được quản lý bởi Quản trị viên.")
        from ui.ui_account_security_forms import profile_security
        profile_security(user)

    with col_editor:
        with st.container(border=True, key="profile_editor_card"):
            render_section_header("Hồ sơ năng lực cá nhân", "Lưu trữ mã hóa AES-256 trên Amazon S3", icon="layers")
            try:
                data = personal_state()["profile"]
                with st.form("personal_profile"):
                    name = st.text_input("Tên hiển thị", value=data.get("display_name", ""), max_chars=100)
                    bio = st.text_area(
                        "Tóm tắt chuyên môn & Tech Stack",
                        value=data.get("bio", ""),
                        height=180,
                        max_chars=2000,
                    )
                    if st.form_submit_button("LƯU CẤU HÌNH HỒ SƠ", type="primary", width="stretch"):
                        update_profile(name, bio)
                        st.success("Đã đồng bộ hồ sơ cá nhân lên Amazon S3.")
            except (StorageError, PermissionError, ValueError) as error:
                st.error(message_vi(error))


def manage_users():
    require_role("ADMIN")
    from ui.ui_account_security_forms import manage_user_status

    render_section_header(
        "Trung tâm quản trị định danh (User IAM)",
        "Khởi tạo tài khoản mới và điều khiển quyền truy cập phiên người dùng",
        badge="ADMIN // IAM",
        icon="shield",
    )
    # Asymmetric [5 : 7] Provisioning + Directory Workspace
    col_create, col_dir = st.columns([5, 7], gap="medium")

    with col_create:
        with st.container(border=True, key="user_provision_card"):
            render_section_header("Khởi tạo tài khoản USER", "Cấp quyền truy cập mới trên kho tài khoản S3", icon="user")
            with st.form("admin_create_user", clear_on_submit=True):
                email = st.text_input("Email định danh", placeholder="operator@domain.com", max_chars=254)
                password = st.text_input("Mật khẩu khởi tạo", type="password", max_chars=1024)
                confirmation = st.text_input("Xác nhận mật khẩu", type="password", max_chars=1024)
                submitted = st.form_submit_button("KHỞI TẠO TÀI KHOẢN", type="primary", width="stretch")
            if submitted:
                try:
                    if password != confirmation:
                        raise ValueError("Mật khẩu không khớp.")
                    create_user(email, password, email)
                    st.success("Đã khởi tạo tài khoản người dùng mới trên S3.")
                except (StorageError, ValueError) as error:
                    st.error(message_vi(error))

    with col_dir:
        manage_user_status()
