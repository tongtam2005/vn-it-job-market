"""Side-by-side HUD Target Dossier Inspector for selected market jobs."""
from urllib.parse import urlparse

import streamlit as st

from auth.auth_session_login import current_user
from moderation.moderation_deleted_ids_cache import display_deleted_ids
from moderation.moderation_store_local_json import ModerationError, get_moderation_store
from services.service_job_user_action import perform_action
from storage.storage_s3_json_store import StorageError
from storage.storage_user_config import user_store
from ui.ui_labels_vietnamese import APPLICATION_STATUS_LABELS, EMPLOYMENT_LABELS, message_vi
from utils.ui import render_job_card, render_section_header, render_status_badge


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
    # Guest needs an app-level rerun so render_account_sidebar() opens the login dialog.
    if current_user() is None:
        st.rerun(scope="app")
    st.rerun()


def close_job_details():
    st.session_state.selected_job_id = None
    st.session_state.pending_action = None


def render_job_details(jobs, skills_df=None):
    job_id = st.session_state.get("selected_job_id")
    if not job_id:
        return
    try:
        deleted = job_id in display_deleted_ids(get_moderation_store(), [job_id])
    except ModerationError as error:
        st.error(message_vi(error))
        return
    if deleted:
        st.info("Tin này đã được gỡ khỏi hệ thống.")
        st.session_state.pending_action = None
        return

    selected = jobs[jobs["job_id"] == job_id]
    with st.container(border=True, key="selected_job_detail_card"):
        h_left, h_right = st.columns([4, 1])
        with h_left:
            render_section_header("Chi tiết tin tuyển dụng")
        with h_right:
            st.button("✕ Đóng", key="close_dossier_btn", on_click=close_job_details, width="stretch")

        if selected.empty:
            st.warning("Tin này không còn trong dữ liệu đang tuyển. Chọn một tin khác để tiếp tục.")
            st.session_state.pending_action = None
            return

        job = selected.iloc[0]
        job_skills = []
        if skills_df is not None and not skills_df.empty and "job_id" in skills_df.columns:
            job_skills = skills_df.loc[skills_df["job_id"] == job_id, "skill"].dropna().tolist()

        emp_type = job.get("employment_type", "")
        emp_label = EMPLOYMENT_LABELS.get(emp_type, emp_type) if emp_type else ""
        exp_text = str(job.get("experience") or "").strip()
        extra_meta = " · ".join(x for x in (exp_text, emp_label) if x)

        render_job_card(
            title=str(job.get("title") or ""),
            company=str(job.get("company") or ""),
            location=str(job.get("location") or ""),
            level=str(job.get("level") or ""),
            salary_text=str(job.get("salary_text") or "Thỏa thuận"),
            skills=job_skills,
            status="ACTIVE",
            timestamp_text=extra_meta,
        )

        if job.get("industry"):
            st.caption(f"Lĩnh vực: {job.get('industry')}")

        url = source_url(job.get("url"))
        if url:
            st.link_button("Mở tin gốc trên ITviec ↗", url, width="stretch")

        user = current_user()
        pending = st.session_state.get("pending_action")
        if pending and not user:
            st.info("Vui lòng đăng nhập ở thanh điều khiển bên trái để lưu hoặc ứng tuyển.")
            if st.button("Hủy thao tác", key="cancel_job_action", width="stretch"):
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
                if st.button(
                    "Bỏ lưu" if saved else "Lưu việc làm",
                    key="job_save",
                    width="stretch",
                ):
                    request_action(action, job_id)
            with right:
                if st.button("Ứng tuyển", key="job_apply", type="primary", width="stretch"):
                    request_action("apply", job_id)

            if user and pending:
                action_label = {
                    "save": "Xác nhận lưu",
                    "unsave": "Xác nhận bỏ lưu",
                    "apply": "Xác nhận ứng tuyển",
                }.get(pending)
                if action_label:
                    if st.button(action_label, key="confirm_job_action", type="primary", width="stretch"):
                        from ui.ui_personal_job_list import job_summary
                        perform_action(pending, job_id, store, summary=job_summary(job))
                        st.session_state.pending_action = None
                        st.session_state._job_action_notice = (
                            "Đã ghi nhận hồ sơ ứng tuyển."
                            if pending == "apply"
                            else "Đã cập nhật danh sách việc làm đã lưu."
                        )
                        st.rerun()

            notice = st.session_state.pop("_job_action_notice", None)
            if notice:
                st.success(notice)

            if application:
                app_status = application["status"]
                render_status_badge(
                    app_status,
                    label_text=APPLICATION_STATUS_LABELS.get(app_status, app_status),
                )
        except (ModerationError, ValueError, PermissionError) as error:
            st.error(message_vi(error))
        except (StorageError, OSError):
            st.error("Chưa thể đồng bộ dữ liệu cá nhân lên S3. Vui lòng thử lại.")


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
