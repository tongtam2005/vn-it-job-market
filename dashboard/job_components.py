"""Public job details with optional login for personal actions."""
from urllib.parse import urlparse

import streamlit as st

from user_storage import user_store
from s3_store import StorageError
from auth import current_user
from ui_labels import APPLICATION_STATUS_LABELS, EMPLOYMENT_LABELS, message_vi
from job_actions import perform_action
from moderation_store import is_job_deleted, ModerationError


def source_url(value):
    if not isinstance(value, str):
        return None
    parsed = urlparse(value)
    if parsed.scheme == "https" and parsed.hostname in ("itviec.com", "www.itviec.com"):
        return value
    return None


def request_action(action, job_id):
    st.session_state.pop("_auth_panel_closed", None)
    st.session_state.selected_job_id = job_id
    st.session_state.pending_action = action
    st.rerun()


def render_job_details(jobs):
    job_id = st.session_state.get("selected_job_id")
    if not job_id:
        return
    try:
        deleted = is_job_deleted(job_id)
    except ModerationError as error:
        st.error(message_vi(error))
        return
    if deleted:
        st.info("Tin này đã được gỡ khỏi hệ thống.")
        st.session_state.pending_action = None
        return
    selected = jobs[jobs["job_id"] == job_id]
    st.subheader("Chi tiết việc làm đang chọn")
    if selected.empty:
        st.warning("Tin này không còn trong dữ liệu đang tuyển. Chọn một tin khác để tiếp tục.")
        st.session_state.pending_action = None
        return
    job = selected.iloc[0]
    st.write(job["title"])
    for label, field in (("Công ty", "company"), ("Địa điểm", "location"),
                         ("Mức lương", "salary_text"), ("Kinh nghiệm", "experience"),
                         ("Cấp bậc", "level"), ("Loại công việc", "employment_type")):
        value = job.get(field, "")
        value = EMPLOYMENT_LABELS.get(value, value) if field == "employment_type" else value
        st.write(f"{label}: {value}")
    url = source_url(job.get("url"))
    if url:
        st.markdown("**Liên kết tuyển dụng:**")
        st.link_button(url, url)
    user = current_user()
    pending = st.session_state.get("pending_action")
    if pending and not user:
        st.info("Vui lòng đăng nhập ở thanh bên để tiếp tục. Việc làm đang chọn sẽ được giữ lại.")
        if st.button("Hủy thao tác", key="cancel_job_action"):
            st.session_state.pending_action = None
            st.rerun()
    try:
        store = user_store() if user else None
        state = store.state(user["user_id"]) if user else None
        saved = job_id in state["saved"] if state else False
        application = state["applications"].get(job_id) if state else None
        left, right = st.columns(2)
        with left:
            action = "unsave" if saved else "save"
            if st.button("Bỏ lưu việc làm" if saved else "Lưu việc làm", key="job_save"):
                request_action(action, job_id)
        with right:
            if st.button("Ứng tuyển", key="job_apply"):
                request_action("apply", job_id)
        if user and pending:
            label = {"save": "Lưu việc làm", "unsave": "Bỏ lưu việc làm", "apply": "Ghi nhận ứng tuyển"}.get(pending)
            if label:
                st.info(f"Tiếp tục: {label} cho việc làm đang chọn.")
                if st.button(label, key="confirm_job_action", type="primary"):
                    from personal_listing import job_summary
                    perform_action(pending, job_id, store, summary=job_summary(job))
                    st.session_state.pending_action = None
                    st.session_state._job_action_notice = "Đã ghi nhận ứng tuyển." if pending == "apply" else "Đã cập nhật việc làm đã lưu."
                    st.rerun()
        notice = st.session_state.pop("_job_action_notice", None)
        if notice:
            st.success(notice)
        if application:
            st.caption(f"Đã ghi nhận: {application['applied_at']} — {APPLICATION_STATUS_LABELS.get(application['status'], application['status'])}")
            if url:
                st.link_button("Tiếp tục ứng tuyển trên ITviec ↗", url)
            st.caption("Hệ thống chỉ ghi nhận lịch sử; bạn tự hoàn tất hồ sơ trên ITviec.")
    except (ModerationError, ValueError, PermissionError) as error:
        st.error(message_vi(error))
    except (StorageError, OSError):
        st.error("Chưa thể lưu dữ liệu cá nhân. Vui lòng thử lại; thao tác đang chọn vẫn được giữ.")
    st.divider()


def open_table_job(table_key, job_ids):
    """Resolve the clicked cell against the exact ordered rows of that table."""
    cells = st.session_state.get(table_key, {}).get("selection", {}).get("cells", [])
    if len(cells) != 1 or len(cells[0]) != 2:
        return
    row, column = cells[0]
    if column != "_details" or type(row) is not int or not 0 <= row < len(job_ids):
        return
    st.session_state.selected_job_id = job_ids[row]
    st.session_state.pending_action = None


