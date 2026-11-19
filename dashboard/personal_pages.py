"""Private pages, guarded before reading any user's S3 data."""
import streamlit as st

from auth import require_role
from ui_labels import APPLICATION_STATUS_LABELS, message_vi
from personal_service import personal_state, update_application, update_profile, create_user
from s3_store import STATUSES, StorageError
from moderation_store import get_moderation_store as ModerationStore, ModerationError, is_job_deleted
from moderation_reads import display_deleted_ids
from render_context import profiled
from personal_listing import list_records, render_summary


def open_job(job_id):
    if is_job_deleted(job_id):
        raise ValueError("Tin này đã được gỡ khỏi hệ thống.")
    st.session_state.selected_job_id = job_id
    st.session_state.pending_action = None
    st.switch_page("market_dashboard.py")


@profiled("page.saved_jobs")
def saved_jobs():
    require_role("USER", "ADMIN")
    st.title("Việc làm đã lưu")
    try:
        saved = personal_state()["saved"]
        deleted = display_deleted_ids(ModerationStore(), saved)
        records = saved
        if not records:
            st.info("Bạn chưa lưu việc làm nào.")
        for job_id, record, summary, removed, unavailable in list_records(records, deleted, "saved"):
            with st.container(border=True, key=f"saved_card_{job_id}"):
                render_summary(job_id, summary, removed, unavailable)
                st.caption(f"Đã lưu: {record['saved_at']}")
                left, right = st.columns(2)
                if left.button("Xem việc làm trên tổng quan thị trường", key=f"saved_open_{job_id}", disabled=removed or unavailable):
                    open_job(job_id)
                if right.button("Bỏ lưu", key=f"saved_remove_{job_id}"):
                    from job_actions import perform_action
                    perform_action("unsave", job_id)
                    st.rerun()
    except (StorageError, PermissionError, ModerationError, ValueError) as error:
        st.error(message_vi(error))


@profiled("page.applications")
def application_history():
    require_role("USER", "ADMIN")
    st.title("Lịch sử ứng tuyển")
    st.caption("Đây là lịch sử bạn ghi nhận; trạng thái không được đồng bộ từ ITviec.")
    try:
        records = personal_state()["applications"]
        deleted = display_deleted_ids(ModerationStore(), records)
        if not records:
            st.info("Bạn chưa ghi nhận ứng tuyển.")
        for job_id, record, summary, removed, unavailable in list_records(records, deleted, "applications"):
            with st.container(border=True, key=f"application_card_{job_id}"):
                render_summary(job_id, summary, removed, unavailable)
                st.caption(f"{record['applied_at']} — {record['application_id']}")
                with st.form(f"application_{record['application_id']}"):
                    status = st.selectbox("Trạng thái", STATUSES, index=STATUSES.index(record["status"]), format_func=APPLICATION_STATUS_LABELS.get)
                    if st.form_submit_button("Cập nhật trạng thái"):
                        update_application(job_id, status)
                        st.success("Đã cập nhật trạng thái.")
                if job_id in deleted:
                    st.caption("Tin đã được gỡ; lịch sử ứng tuyển của bạn vẫn được giữ.")
                if st.button("Xem việc làm trên tổng quan thị trường", key=f"application_open_{job_id}", disabled=removed or unavailable):
                    open_job(job_id)
    except (StorageError, PermissionError, ValueError, ModerationError) as error:
        st.error(message_vi(error))


@profiled("page.profile")
def profile():
    user = require_role("USER", "ADMIN")
    st.title("Hồ sơ cá nhân")
    with st.container(border=True, key="profile_card"):
        st.write(f"Tên đăng nhập: {user['username']}")
        st.write(f"Email: {user['email']}")
        st.caption("Tên đăng nhập, email đăng nhập và quyền do quản trị viên quản lý.")
        try:
            data = personal_state()["profile"]
            with st.form("personal_profile"):
                name = st.text_input("Tên hiển thị", value=data.get("display_name", ""), max_chars=100)
                bio = st.text_area("Giới thiệu", value=data.get("bio", ""), max_chars=2000)
                if st.form_submit_button("Lưu hồ sơ", type="primary"):
                    update_profile(name, bio)
                    st.success("Đã lưu hồ sơ trên S3.")
        except (StorageError, PermissionError, ValueError) as error:
            st.error(message_vi(error))


    from account_security_ui import profile_security
    profile_security(user)


def manage_users():
    require_role("ADMIN")
    from account_security_ui import manage_user_status
    st.title("Tạo tài khoản người dùng")
    with st.container(border=True, key="user_create_card"):
        with st.form("admin_create_user", clear_on_submit=True):
            email = st.text_input("Email", max_chars=254)
            password = st.text_input("Mật khẩu ban đầu", type="password", max_chars=1024)
            confirmation = st.text_input("Nhập lại mật khẩu", type="password", max_chars=1024)
            submitted = st.form_submit_button("Tạo người dùng", type="primary")
        if submitted:
            try:
                if password != confirmation:
                    raise ValueError("Mật khẩu không khớp.")
                create_user(email, password, email)
                st.success("Đã tạo tài khoản người dùng trên S3.")
            except (StorageError, ValueError) as error:
                st.error(message_vi(error))

    manage_user_status()

