"""Public entrypoint: authentication never gates the market dashboard."""
import streamlit as st
import time
from core.core_render_request_cache import begin_render, end_render, record
from utils.ui import apply_global_styles, render_hero_banner

begin_render()
render_started = time.perf_counter()

from auth.auth_session_login import current_user, render_account_sidebar
from pages.page_personal_account import saved_jobs, application_history, profile, manage_users
from pages.page_admin_job_moderation import job_management
from moderation.moderation_change_watch import watch_moderation
from pages.page_admin_data_quality import data_quality
from services.service_expired_retention import ensure_daily_retention_check

st.set_page_config(
    page_title="Thị trường việc làm CNTT Việt Nam",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

apply_global_styles()
render_hero_banner(
    title="Vietnam IT Job Market Analytics",
    subtitle="Nền tảng phân tích dữ liệu tuyển dụng, vector kỹ năng công nghệ và chỉ số nhân lực CNTT Việt Nam.",
    eyebrow="TELEMETRY ONLINE // AP-SOUTHEAST-1",
    tags=("REAL-TIME ANALYTICS", "SKILL VECTORS", "COMPENSATION MATRIX"),
    icon="radar",
    show_vn_clock=True,
)

watch_moderation()
try:
    ensure_daily_retention_check()
except Exception:
    pass
pages = [st.Page("pages/page_market_overview.py", title="Tổng quan thị trường", default=True)]
user = current_user()
if user:
    pages.extend([
        st.Page(saved_jobs, title="Việc làm đã lưu", url_path="saved-jobs"),
        st.Page(application_history, title="Lịch sử ứng tuyển", url_path="applications"),
        st.Page(profile, title="Hồ sơ cá nhân", url_path="profile"),
    ])
if user and user["role"] == "ADMIN":
    pages.append(st.Page("pages/page_admin_system_status.py", title="Trạng thái hệ thống", url_path="System_Status"))
    pages.append(st.Page(manage_users, title="Quản lý người dùng", url_path="manage-users"))
    pages.append(st.Page(job_management, title="Quản lý việc làm", url_path="job-management"))
    pages.append(st.Page(data_quality, title="Chất lượng dữ liệu", url_path="data-quality"))
try:
    navigation = {"TỔNG QUAN": pages[:1]}
    if user:
        navigation["TÀI KHOẢN"] = pages[1:4]
    if user and user["role"] == "ADMIN":
        navigation["QUẢN TRỊ"] = pages[4:]
    st.navigation(navigation).run()
finally:
    # Append account controls after the current page's sidebar filters, including empty states.
    render_account_sidebar()
    # Only shown after a credential failure, not an always-visible AWS control.
    if st.session_state.get("_aws_reconnect_required"):
        from core.core_aws_client_cache import reset_clients
        st.sidebar.info("Phiên AWS trên máy chưa hợp lệ. Đăng nhập AWS lại trên máy rồi thử kết nối lại.")
        if st.sidebar.button("Thử lại kết nối", key="retry_expired_aws"):
            reset_clients()
            st.session_state.pop("_aws_reconnect_required", None)
            st.session_state.pop("_aws_failed_services", None)
            st.rerun()
    record("page.total", time.perf_counter() - render_started)
    end_render()

