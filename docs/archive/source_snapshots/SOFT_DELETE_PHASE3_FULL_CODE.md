# Full code — Soft delete Phase 3

Current full source/config files for Phase 3 in the existing project.

## .gitignore

````text
.streamlit/secrets.toml
.streamlit/secrets.toml.phase2.bak
.streamlit/secrets.toml.phase3.bak
.venv/
__pycache__/
*.pyc
data/user/
data/control/
````

## requirements.txt

````text
requests
beautifulsoup4
boto3>=1.37.32,<2
pandas
pyarrow
python-dotenv
streamlit>=1.48,<2
plotly>=5,<7
````

## dashboard/app.py

````python
"""Public entrypoint: authentication never gates the market dashboard."""
import streamlit as st

from auth import current_user, render_account_sidebar
from personal_pages import saved_jobs, application_history, profile, manage_users
from job_management import job_management, deleted_jobs_page
from moderation_watch import watch_moderation
from admin_monitoring import data_quality, crawl_status

st.set_page_config(
    page_title="Vietnam IT Job Market Platform",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

with st.sidebar:
    if st.button("Kết nối lại AWS", key="refresh_aws_connection",
                 help="Sau khi gia hạn phiên AWS trên máy, bấm để tải lại kết nối S3 và Athena."):
        st.cache_resource.clear()
        st.cache_data.clear()
        st.rerun()

watch_moderation()
render_account_sidebar()
pages = [st.Page("market_dashboard.py", title="Dashboard", default=True)]
user = current_user()
if user:
    pages.extend([
        st.Page(saved_jobs, title="Việc làm đã lưu", url_path="saved-jobs"),
        st.Page(application_history, title="Lịch sử ứng tuyển", url_path="applications"),
        st.Page(profile, title="Hồ sơ cá nhân", url_path="profile"),
    ])
if user and user["role"] == "ADMIN":
    pages.append(st.Page("pages/1_System_Status.py", title="System Status"))
    pages.append(st.Page(manage_users, title="Quản lý tài khoản", url_path="manage-users"))
    pages.append(st.Page(job_management, title="Job Management", url_path="job-management"))
    pages.append(st.Page(deleted_jobs_page, title="Deleted Jobs", url_path="deleted-jobs"))
    pages.append(st.Page(data_quality, title="Data Quality", url_path="data-quality"))
    pages.append(st.Page(crawl_status, title="Crawl Status", url_path="crawl-status"))
st.navigation(pages).run()
````

## dashboard/auth.py

````python
"""Optional session login and server-side role checks for Streamlit."""
import time
import math
from collections.abc import Mapping

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

from passwords import hash_password, verify_password
from s3_store import StorageError

# Unknown usernames still pay the password hashing cost.
DUMMY_HASH = hash_password("dummy-account-password")


def init_session():
    defaults = dict(logged_in=False, user_id=None, username=None, email=None,
                    role="GUEST", pending_action=None, selected_job_id=None,
                    _auth_username=None, _login_failures=0, _login_retry_at=0.0)
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def configured_users():
    from user_storage import auth_config, user_store
    config = auth_config()
    if config.get("backend", "secrets" if "users" in config else "s3") == "s3":
        return user_store().accounts()
    users = config.get("users", {})
    return users if isinstance(users, Mapping) else {}

def valid_account(account):
    return (isinstance(account, Mapping)
            and account.get("enabled", True) is True
            and account.get("role") in ("USER", "ADMIN")
            and bool(account.get("user_id"))
            and isinstance(account.get("password_hash"), str))


def current_user():
    init_session()
    if not st.session_state.logged_in:
        return None
    # Resolve role from server configuration, never from a UI field or query parameter.
    username = st.session_state._auth_username
    try:
        account = configured_users().get(username)
    except StorageError:
        st.session_state._auth_unavailable = True
        return None
    if not valid_account(account):
        logout()
        return None
    st.session_state._auth_unavailable = False
    user = dict(user_id=account["user_id"], username=username,
                email=account.get("email", ""), role=account["role"])
    st.session_state.update(user)
    return user


def login(username, password):
    init_session()
    st.session_state._login_error = None
    if time.monotonic() < st.session_state._login_retry_at:
        st.session_state._login_error = "throttled"
        return False
    username = username.strip().lower()
    try:
        accounts = configured_users()
        # Existing accounts retain their original keys/user_id; email is an alias.
        if "@" in username:
            matches = [(key, value) for key, value in accounts.items()
                       if str(value.get("email", "")).strip().lower() == username]
            username = matches[0][0] if len(matches) == 1 else ""
        account = accounts.get(username)
    except StorageError:
        st.session_state._auth_unavailable = True
        st.session_state._login_error = "storage"
        return None
    encoded = account["password_hash"] if valid_account(account) else DUMMY_HASH
    verified = verify_password(password, encoded)
    if not valid_account(account) or not verified:
        st.session_state._login_error = "credentials"
        failures = st.session_state._login_failures + 1
        st.session_state._login_failures = failures
        st.session_state._login_retry_at = time.monotonic() + min(2 ** min(failures, 6), 60)
        return False
    st.session_state.update(logged_in=True, _auth_username=username,
                            _login_failures=0, _login_retry_at=0.0)
    return current_user() is not None


def login_error_message():
    remaining = max(0, math.ceil(st.session_state._login_retry_at - time.monotonic()))
    if st.session_state.get("_login_error") == "storage" or st.session_state.get("_auth_unavailable"):
        return "Chưa kết nối được kho tài khoản S3. Vui lòng thử lại sau."
    if st.session_state.get("_login_error") == "throttled":
        return f"Bạn đang thử quá nhanh. Vui lòng chờ {remaining} giây rồi đăng nhập lại."
    suffix = f" Chờ {remaining} giây trước lần thử tiếp theo." if remaining else ""
    return "Email hoặc mật khẩu chưa đúng. Nhập email đầy đủ và kiểm tra mật khẩu." + suffix


def logout():
    for key in ("logged_in", "user_id", "username", "email", "role", "_auth_username"):
        st.session_state.pop(key, None)
    # Personal state must not carry over to another account in the same session.
    st.session_state.pending_action = None
    st.session_state.selected_job_id = None
    st.session_state.pop('_job_action_notice', None)
    st.session_state.pop("_admin_delete_pending", None)
    st.session_state.pop("_audit_cursor", None)
    st.session_state.pop("_audit_cursor_stack", None)
    for key in ("auth_login_email", "auth_login_password", "_login_error", "_auth_unavailable"):
        st.session_state.pop(key, None)
    init_session()


def require_role(*roles):
    user = current_user()
    if user is None or user["role"] not in roles:
        st.error("Bạn không có quyền truy cập trang này. Vui lòng đăng nhập bằng tài khoản có quyền phù hợp.")
        st.stop()
    return user


def render_account_sidebar():
    user = current_user()
    with st.sidebar:
        notice = st.session_state.pop("_auth_notice", None)
        if notice:
            st.success(notice)
        if user:
            st.write(f"Tài khoản: {user['email']} ({user['role']})")
            if st.button("Đăng xuất", key="auth_logout"):
                logout()
                st.rerun()
        else:
            st.caption("Bạn đang xem với tư cách GUEST. Dashboard luôn công khai.")
            with st.expander("Đăng nhập", expanded=bool(st.session_state.pending_action)):
                try:
                    ready = bool(configured_users())
                except StorageError as error:
                    st.warning(str(error))
                    return
                if not ready:
                    st.info("Chưa cấu hình tài khoản. Bạn vẫn có thể xem Dashboard.")
                    return
                with st.form("auth_login", clear_on_submit=False):
                    username = st.text_input("Email đăng nhập", max_chars=254, key="auth_login_email")
                    password = st.text_input("Mật khẩu", type="password", max_chars=1024, key="auth_login_password")
                    submitted = st.form_submit_button("Đăng nhập")
                if submitted:
                    if login(username, password):
                        st.rerun()
                    st.error(login_error_message())
            from registration import registration_enabled, register_user
            if registration_enabled():
                with st.expander("Tạo tài khoản USER"):
                    st.caption("Dùng email làm tên đăng nhập. Mật khẩu ít nhất 8 ký tự.")
                    with st.form("auth_signup", clear_on_submit=True):
                        signup_email = st.text_input("Email", max_chars=254)
                        signup_password = st.text_input("Mật khẩu mới", type="password", max_chars=1024)
                        signup_confirmation = st.text_input("Nhập lại mật khẩu", type="password", max_chars=1024)
                        signup_submitted = st.form_submit_button("Đăng ký")
                    if signup_submitted:
                        try:
                            registered = register_user(signup_email,
                                                       signup_password, signup_confirmation)
                        except (StorageError, ValueError) as error:
                            st.error(str(error))
                        else:
                            # Keep selected_job_id and pending_action while signing in.
                            signed_in = login(registered, signup_password)
                            st.session_state._auth_notice = (
                                "Đã đăng ký và đăng nhập thành công." if signed_in
                                else "Đã tạo tài khoản. Bạn có thể đăng nhập bằng tài khoản mới.")
                            st.rerun()
````

## dashboard/market_dashboard.py

````python
import os
import time

import boto3
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from job_components import render_job_details, render_job_picker
from job_data import load_jobs, load_skills
from moderation_store import filter_public_jobs, ModerationError

AWS_REGION = "ap-southeast-1"
ATHENA_DATABASE = "vn_it_job_market"
ATHENA_OUTPUT = (
    "s3://vn-it-job-market-data-381924757765-ap-southeast-1-an/"
    "control/athena-results/"
)

os.environ.setdefault("AWS_REGION", AWS_REGION)
os.environ.setdefault("AWS_DEFAULT_REGION", AWS_REGION)


st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@300;400;500;600;700;800&family=JetBrains+Mono:wght@400;500;700&display=swap');

:root {
    --bg-main: #090d16;
    --card-bg: rgba(15, 23, 42, 0.75);
    --card-border: rgba(56, 189, 248, 0.15);
    --accent-blue: #00f0ff;
    --accent-indigo: #6366f1;
    --accent-purple: #a855f7;
    --accent-green: #10b981;
    --text-primary: #f8fafc;
    --text-secondary: #94a3b8;
    --text-muted: #64748b;
}

html, body, [class*="css"] {
    font-family: 'Plus Jakarta Sans', sans-serif;
}

.stApp {
    background-color: var(--bg-main);
    background-image: 
        radial-gradient(at 0% 0%, rgba(99, 102, 241, 0.12) 0px, transparent 50%),
        radial-gradient(at 100% 0%, rgba(0, 240, 255, 0.1) 0px, transparent 50%),
        radial-gradient(at 50% 100%, rgba(168, 85, 247, 0.08) 0px, transparent 50%);
    background-attachment: fixed;
}

.block-container {
    max-width: 1600px;
    padding-top: 1.2rem;
    padding-bottom: 2.5rem;
}

header[data-testid="stHeader"] {
    background: transparent;
}

#MainMenu, footer {
    visibility: hidden;
}

section[data-testid="stSidebar"] {
    background: rgba(10, 15, 29, 0.85);
    backdrop-filter: blur(16px);
    border-right: 1px solid rgba(255, 255, 255, 0.08);
}

section[data-testid="stSidebar"] * {
    color: var(--text-primary);
}

section[data-testid="stSidebar"] label {
    color: var(--text-secondary) !important;
    font-size: 0.82rem;
    font-weight: 600;
    letter-spacing: 0.3px;
}

section[data-testid="stSidebar"] [data-baseweb="select"] > div,
section[data-testid="stSidebar"] input {
    background: rgba(15, 23, 42, 0.6) !important;
    border: 1px solid rgba(255, 255, 255, 0.12) !important;
    border-radius: 10px !important;
    color: var(--text-primary) !important;
}

section[data-testid="stSidebar"] [data-baseweb="tag"] {
    background: linear-gradient(135deg, rgba(99, 102, 241, 0.4), rgba(168, 85, 247, 0.4)) !important;
    border: 1px solid rgba(255, 255, 255, 0.2);
}

section[data-testid="stSidebar"] button {
    border-radius: 10px;
    border: 1px solid rgba(0, 240, 255, 0.3);
    background: linear-gradient(135deg, rgba(0, 240, 255, 0.15), rgba(99, 102, 241, 0.2));
    color: var(--accent-blue);
    font-weight: 700;
    transition: all 0.3s ease;
}

section[data-testid="stSidebar"] button:hover {
    border-color: var(--accent-blue);
    box-shadow: 0 0 15px rgba(0, 240, 255, 0.3);
    transform: translateY(-1px);
}

.hero-card {
    position: relative;
    padding: 32px;
    border-radius: 20px;
    background: linear-gradient(135deg, rgba(15, 23, 42, 0.9) 0%, rgba(30, 41, 59, 0.7) 100%);
    border: 1px solid var(--card-border);
    box-shadow: 0 20px 40px rgba(0, 0, 0, 0.4);
    backdrop-filter: blur(12px);
    overflow: hidden;
    margin-bottom: 24px;
}

.hero-card::after {
    content: "";
    position: absolute;
    top: -50%;
    right: -20%;
    width: 400px;
    height: 400px;
    background: radial-gradient(circle, rgba(0, 240, 255, 0.15) 0%, transparent 70%);
    pointer-events: none;
}

.badge-live {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 4px 12px;
    border-radius: 20px;
    background: rgba(16, 185, 129, 0.1);
    border: 1px solid rgba(16, 185, 129, 0.3);
    color: var(--accent-green);
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.75rem;
    font-weight: 600;
}

.pulse-dot {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background-color: var(--accent-green);
    box-shadow: 0 0 8px var(--accent-green);
}

.hero-title {
    font-size: 2.2rem;
    font-weight: 800;
    color: var(--text-primary);
    margin: 12px 0 6px 0;
    letter-spacing: -0.5px;
}

.hero-title span {
    background: linear-gradient(90deg, var(--accent-blue), var(--accent-indigo), var(--accent-purple));
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
}

.hero-subtitle {
    color: var(--text-secondary);
    font-size: 0.95rem;
    max-width: 800px;
    margin-bottom: 20px;
}

.tech-pipeline {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
}

.tech-node {
    padding: 4px 12px;
    border-radius: 6px;
    background: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.1);
    color: var(--text-secondary);
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.75rem;
}

.tech-arrow {
    color: var(--accent-blue);
    font-size: 0.8rem;
}

div[data-testid="stMetric"] {
    background: var(--card-bg);
    border: 1px solid var(--card-border);
    border-radius: 16px;
    padding: 18px;
    box-shadow: 0 10px 25px rgba(0, 0, 0, 0.3);
    backdrop-filter: blur(10px);
    transition: transform 0.2s ease, border-color 0.2s ease;
}

div[data-testid="stMetric"]:hover {
    transform: translateY(-2px);
    border-color: rgba(0, 240, 255, 0.4);
}

div[data-testid="stMetricLabel"] {
    color: var(--text-secondary) !important;
    font-size: 0.8rem !important;
    font-weight: 600 !important;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}

div[data-testid="stMetricValue"] {
    color: var(--text-primary) !important;
    font-size: 1.8rem !important;
    font-weight: 800 !important;
}

div[data-testid="stMetricDelta"] {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.75rem !important;
}

.section-header {
    display: flex;
    flex-direction: column;
    margin: 18px 0 10px 0;
}

.section-title {
    color: var(--text-primary);
    font-size: 1.1rem;
    font-weight: 700;
    display: flex;
    align-items: center;
    gap: 8px;
}

.section-caption {
    color: var(--text-muted);
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.7rem;
    margin-top: 2px;
}

div[data-testid="stPlotlyChart"] {
    background: var(--card-bg);
    border: 1px solid var(--card-border);
    border-radius: 16px;
    padding: 12px;
    box-shadow: 0 10px 25px rgba(0, 0, 0, 0.3);
    backdrop-filter: blur(10px);
}

div[data-testid="stDataFrame"] {
    background: var(--card-bg);
    border: 1px solid var(--card-border);
    border-radius: 16px;
    overflow: hidden;
    box-shadow: 0 10px 25px rgba(0, 0, 0, 0.3);
}

.footer-bar {
    text-align: center;
    color: var(--text-muted);
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.75rem;
    margin-top: 40px;
    padding: 20px;
    border-top: 1px solid rgba(255, 255, 255, 0.05);
}
</style>
""",
    unsafe_allow_html=True,
)


def apply_chart_style(fig, height=380):
    fig.update_layout(
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=15, r=15, t=20, b=15),
        font=dict(family="Plus Jakarta Sans, sans-serif", color="#94a3b8", size=11),
        hoverlabel=dict(
            bgcolor="#0f172a",
            bordercolor="#00f0ff",
            font_color="#f8fafc",
            font_size=12,
            font_family="Plus Jakarta Sans, sans-serif",
        ),
        showlegend=False,
    )
    fig.update_xaxes(
        showgrid=True,
        gridcolor="rgba(255, 255, 255, 0.05)",
        zeroline=False,
        linecolor="rgba(255, 255, 255, 0.1)",
        tickfont=dict(size=10, color="#64748b"),
    )
    fig.update_yaxes(
        showgrid=True,
        gridcolor="rgba(255, 255, 255, 0.05)",
        zeroline=False,
        linecolor="rgba(255, 255, 255, 0.1)",
        tickfont=dict(size=10, color="#64748b"),
    )
    return fig


def render_section_header(title, caption):
    st.markdown(
        f"""
        <div class="section-header">
            <div class="section-title">{title}</div>
            <div class="section-caption">{caption}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


st.markdown(
    """
<div class="hero-card">
    <div class="badge-live">
        <span class="pulse-dot"></span>
        AWS ANALYTICS ENGINE // ONLINE
    </div>
    <div class="hero-title">
        VIETNAM <span>IT JOB MARKET</span>
    </div>
    <div class="hero-subtitle">
        Nền tảng phân tích thị trường tuyển dụng Công nghệ Thông tin Việt Nam theo thời gian thực.
    </div>
    <div class="tech-pipeline">
        <span class="tech-node">ITviec Crawler</span>
        <span class="tech-arrow">➔</span>
        <span class="tech-node">Amazon S3</span>
        <span class="tech-arrow">➔</span>
        <span class="tech-node">AWS Glue</span>
        <span class="tech-arrow">➔</span>
        <span class="tech-node">Amazon Athena</span>
        <span class="tech-arrow">➔</span>
        <span class="tech-node">Streamlit Dashboard</span>
    </div>
</div>
""",
    unsafe_allow_html=True,
)

try:
    with st.spinner("Đang kết nối & tải dữ liệu từ AWS Athena..."):
        jobs = filter_public_jobs(load_jobs())
        skills = load_skills()
except ModerationError as error:
    st.error(str(error))
    st.stop()
except Exception as error:
    st.error("Lỗi khi kết nối hoặc truy vấn dữ liệu từ AWS Athena.")
    st.code(str(error))
    st.stop()

render_job_details(jobs)

st.sidebar.markdown(
    """
<div style="font-size: 1.1rem; font-weight: 800; color: #f8fafc; letter-spacing: 0.5px;">⚡ CONTROL CENTER</div>
<div style="font-family: 'JetBrains Mono', monospace; font-size: 0.7rem; color: #64748b; margin-bottom: 15px;">REGION: ap-southeast-1</div>
""",
    unsafe_allow_html=True,
)


def get_unique_options(column):
    if column not in jobs.columns or jobs[column].empty:
        return []
    return sorted(
        str(v) for v in jobs[column].dropna().unique().tolist() if str(v).strip()
    )


keyword = st.sidebar.text_input("🔍 Tìm vị trí / Công ty", placeholder="Python, Java, Data...")
selected_location = st.sidebar.multiselect("📍 Địa điểm", get_unique_options("location"))
selected_level = st.sidebar.multiselect("🎯 Cấp bậc", get_unique_options("level"))
selected_experience = st.sidebar.multiselect("🧠 Kinh nghiệm", get_unique_options("experience"))
selected_company = st.sidebar.multiselect("🏢 Công ty", get_unique_options("company"))
salary_only = st.sidebar.toggle("💰 Chỉ tin có lương công khai")

if st.sidebar.button("↻ Đồng bộ dữ liệu mới", use_container_width=True):
    st.cache_data.clear()
    st.rerun()

filtered = jobs.copy()

if filtered.empty:
    st.warning("Không có dữ liệu trong cơ sở dữ liệu.")
    st.stop()

if keyword:
    title_match = filtered["title"].fillna("").str.contains(keyword, case=False, regex=False)
    company_match = filtered["company"].fillna("").str.contains(keyword, case=False, regex=False)
    filtered = filtered[title_match | company_match]

if selected_location:
    filtered = filtered[filtered["location"].isin(selected_location)]

if selected_level:
    filtered = filtered[filtered["level"].isin(selected_level)]

if selected_experience:
    filtered = filtered[filtered["experience"].isin(selected_experience)]

if selected_company:
    filtered = filtered[filtered["company"].isin(selected_company)]

if salary_only and "salary_available" in filtered.columns:
    filtered = filtered[filtered["salary_available"] == True]

if filtered.empty:
    st.info("Không tìm thấy tin tuyển dụng nào phù hợp với bộ lọc.")
    st.stop()

filtered_ids = set(filtered["job_id"].dropna().tolist())
filtered_skills = skills[skills["job_id"].isin(filtered_ids)] if not skills.empty else pd.DataFrame(columns=["job_id", "skill"])

total_jobs = len(filtered)
companies_count = filtered["company"].nunique() if "company" in filtered.columns else 0
salary_jobs_count = int(filtered["salary_available"].sum()) if "salary_available" in filtered.columns else 0
unique_skills_count = filtered_skills["skill"].nunique() if not filtered_skills.empty else 0

seven_days_ago = pd.Timestamp.now().normalize() - pd.Timedelta(days=7)
new_jobs_count = int(filtered["posted_date"].ge(seven_days_ago).sum()) if "posted_date" in filtered.columns else 0

last_update = filtered["last_seen"].max() if "last_seen" in filtered.columns else pd.NaT
update_text = "N/A" if pd.isna(last_update) else last_update.strftime("%d/%m/%Y %H:%M")

st.markdown(
    f"""
    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px;">
        <div style="font-family: 'JetBrains Mono', monospace; font-size: 0.75rem; color: #64748b;">
            STATUS: <span style="color: #10b981;">DATASET_ACTIVE</span> | MATCHED: {total_jobs} RECORDS
        </div>
        <div style="font-family: 'JetBrains Mono', monospace; font-size: 0.75rem; color: #64748b;">
            LAST_UPDATE: {update_text}
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Tin đang tuyển", f"{total_jobs:,}", "ACTIVE")
k2.metric("Công ty", f"{companies_count:,}", "COMPANIES")
k3.metric("Mới (7 ngày)", f"{new_jobs_count:,}", "NEW")
k4.metric("Có lương", f"{salary_jobs_count:,}", "DISCLOSED")
k5.metric("Kỹ năng", f"{unique_skills_count:,}", "SKILLS")

st.markdown("<br>", unsafe_allow_html=True)

col_a1, col_a2 = st.columns([1.35, 1], gap="medium")

with col_a1:
    render_section_header("📈 Xu hướng tin đăng theo thời gian", "METRIC: DAILY_POSTED_JOBS")
    if "posted_date" in filtered.columns and not filtered["posted_date"].dropna().empty:
        trend_df = (
            filtered.dropna(subset=["posted_date"])
            .assign(day=lambda x: x["posted_date"].dt.date)
            .groupby("day")
            .size()
            .reset_index(name="jobs")
            .sort_values("day")
        )
        fig_trend = go.Figure()
        fig_trend.add_trace(
            go.Scatter(
                x=trend_df["day"],
                y=trend_df["jobs"],
                mode="lines",
                line=dict(color="#00f0ff", width=2.5, shape="spline"),
                fill="tozeroy",
                fillcolor="rgba(0, 240, 255, 0.08)",
                hovertemplate="<b>%{x}</b><br>Số tin: %{y}<extra></extra>",
            )
        )
        apply_chart_style(fig_trend, height=380)
        st.plotly_chart(fig_trend, use_container_width=True, config={"displayModeBar": False})
    else:
        st.info("Chưa có dữ liệu ngày đăng.")

with col_a2:
    render_section_header("🏆 Top công ty tuyển dụng", "METRIC: TOP_RECRUITERS")
    if "company" in filtered.columns and not filtered["company"].dropna().empty:
        comp_df = (
            filtered["company"]
            .fillna("N/A")
            .value_counts()
            .head(10)
            .reset_index()
        )
        comp_df.columns = ["company", "jobs"]
        comp_df = comp_df.sort_values("jobs", ascending=True)

        fig_comp = px.bar(
            comp_df,
            x="jobs",
            y="company",
            orientation="h",
            text="jobs",
            color="jobs",
            color_continuous_scale=["#6366f1", "#00f0ff"],
        )
        apply_chart_style(fig_comp, height=380)
        fig_comp.update_layout(coloraxis_showscale=False)
        fig_comp.update_traces(textposition="outside", cliponaxis=False)
        st.plotly_chart(fig_comp, use_container_width=True, config={"displayModeBar": False})
    else:
        st.info("Chưa có dữ liệu công ty.")

col_b1, col_b2 = st.columns(2, gap="medium")

with col_b1:
    render_section_header("🔥 Kỹ năng yêu cầu nhiều nhất", "METRIC: SKILL_DEMAND_FREQUENCY")
    if not filtered_skills.empty:
        skill_df = (
            filtered_skills["skill"]
            .value_counts()
            .head(10)
            .reset_index()
        )
        skill_df.columns = ["skill", "jobs"]
        skill_df = skill_df.sort_values("jobs", ascending=True)

        fig_skill = px.bar(
            skill_df,
            x="jobs",
            y="skill",
            orientation="h",
            text="jobs",
            color="jobs",
            color_continuous_scale=["#a855f7", "#00f0ff"],
        )
        apply_chart_style(fig_skill, height=380)
        fig_skill.update_layout(coloraxis_showscale=False)
        fig_skill.update_traces(textposition="outside", cliponaxis=False)
        st.plotly_chart(fig_skill, use_container_width=True, config={"displayModeBar": False})
    else:
        st.info("Không tìm thấy dữ liệu kỹ năng.")

with col_b2:
    render_section_header("🎯 Phân bố theo cấp bậc", "METRIC: JOB_LEVEL_DISTRIBUTION")
    if "level" in filtered.columns and not filtered["level"].dropna().empty:
        level_df = filtered["level"].fillna("N/A").value_counts().reset_index()
        level_df.columns = ["level", "jobs"]
        level_df = level_df.sort_values("jobs", ascending=True)

        fig_level = px.bar(
            level_df,
            x="jobs",
            y="level",
            orientation="h",
            text="jobs",
            color="jobs",
            color_continuous_scale=["#10b981", "#00f0ff"],
        )
        apply_chart_style(fig_level, height=380)
        fig_level.update_layout(coloraxis_showscale=False)
        fig_level.update_traces(textposition="outside", cliponaxis=False)
        st.plotly_chart(fig_level, use_container_width=True, config={"displayModeBar": False})
    else:
        st.info("Chưa có dữ liệu cấp bậc.")

col_c1, col_c2 = st.columns(2, gap="medium")

with col_c1:
    render_section_header("📍 Phân bố địa điểm", "METRIC: LOCATION_RATIO")
    if "location" in filtered.columns and not filtered["location"].dropna().empty:
        loc_df = filtered["location"].fillna("Khác").value_counts().reset_index()
        loc_df.columns = ["location", "jobs"]
        if len(loc_df) > 5:
            top_loc = loc_df.head(5).copy()
            other_cnt = int(loc_df.iloc[5:]["jobs"].sum())
            loc_df = pd.concat([top_loc, pd.DataFrame([{"location": "Khác", "jobs": other_cnt}])], ignore_index=True)

        fig_loc = go.Figure(
            data=[
                go.Pie(
                    labels=loc_df["location"],
                    values=loc_df["jobs"],
                    hole=0.65,
                    textinfo="percent",
                    marker=dict(colors=["#00f0ff", "#6366f1", "#a855f7", "#10b981", "#f59e0b", "#475569"]),
                    hovertemplate="<b>%{label}</b><br>Số tin: %{value}<br>Tỷ lệ: %{percent}<extra></extra>",
                )
            ]
        )
        apply_chart_style(fig_loc, height=360)
        fig_loc.update_layout(
            showlegend=True,
            legend=dict(orientation="v", y=0.5, x=1.02, font=dict(color="#94a3b8", size=10)),
        )
        st.plotly_chart(fig_loc, use_container_width=True, config={"displayModeBar": False})
    else:
        st.info("Chưa có dữ liệu địa điểm.")

with col_c2:
    render_section_header("🧩 Yêu cầu kinh nghiệm", "METRIC: EXPERIENCE_REQUIRED")
    if "experience" in filtered.columns and not filtered["experience"].dropna().empty:
        exp_order = ["Không yêu cầu", "< 1 năm", "1 - 3 năm", "3 - 5 năm", "5+ năm", "Không xác định"]
        exp_df = filtered["experience"].fillna("Không xác định").value_counts().reindex(exp_order, fill_value=0).reset_index()
        exp_df.columns = ["experience", "jobs"]
        exp_df = exp_df[exp_df["jobs"] > 0]

        fig_exp = px.bar(
            exp_df,
            x="experience",
            y="jobs",
            text="jobs",
            color="jobs",
            color_continuous_scale=["#00f0ff", "#6366f1"],
        )
        apply_chart_style(fig_exp, height=360)
        fig_exp.update_layout(coloraxis_showscale=False)
        fig_exp.update_traces(textposition="outside", cliponaxis=False)
        st.plotly_chart(fig_exp, use_container_width=True, config={"displayModeBar": False})
    else:
        st.info("Chưa có dữ liệu kinh nghiệm.")

render_section_header("🛰️ Danh sách tin tuyển dụng chi tiết", "DATABASE: ACTIVE_JOBS_TABLE")

table_columns = [
    "posted_date",
    "title",
    "company",
    "location",
    "salary_text",
    "experience",
    "level",
    "url",
]

available_cols = [c for c in table_columns if c in filtered.columns]
data_table = filtered[available_cols].copy()

if "posted_date" in data_table.columns:
    data_table = data_table.sort_values("posted_date", ascending=False)

st.dataframe(
    data_table,
    use_container_width=True,
    hide_index=True,
    height=450,
    column_config={
        "posted_date": st.column_config.DateColumn("Ngày đăng", format="DD/MM/YYYY", width="small"),
        "title": st.column_config.TextColumn("Vị trí tuyển dụng", width="large"),
        "company": st.column_config.TextColumn("Công ty", width="medium"),
        "location": st.column_config.TextColumn("Địa điểm", width="small"),
        "salary_text": st.column_config.TextColumn("Mức lương", width="medium"),
        "experience": st.column_config.TextColumn("Kinh nghiệm", width="small"),
        "level": st.column_config.TextColumn("Cấp bậc", width="small"),
        "url": st.column_config.LinkColumn("Liên kết", display_text="Xem nguồn ITviec ↗", width="small"),
    },
)

render_job_picker(filtered)

st.markdown(
    """
<div class="footer-bar">
    VIETNAM IT JOB MARKET ANALYTICS PLATFORM // POWERED BY AWS ATHENA & STREAMLIT
</div>
""",
    unsafe_allow_html=True,
)
````

## dashboard/job_data.py

````python
"""Shared Athena readers. Moderation never rewrites source data or Parquet."""
import os
import time
import boto3
import pandas as pd
import streamlit as st
from moderation_config import moderation_settings

AWS_REGION = "ap-southeast-1"
ATHENA_DATABASE = "vn_it_job_market"
ATHENA_OUTPUT = (
    "s3://vn-it-job-market-data-381924757765-ap-southeast-1-an/"
    "control/athena-results/"
)

os.environ.setdefault("AWS_REGION", AWS_REGION)
os.environ.setdefault("AWS_DEFAULT_REGION", AWS_REGION)


@st.cache_resource
def get_athena_client():
    session = boto3.Session(region_name=AWS_REGION)
    return session.client("athena", region_name=AWS_REGION)


def run_athena_query(sql):
    client = get_athena_client()
    response = client.start_query_execution(
        QueryString=sql,
        QueryExecutionContext={"Database": ATHENA_DATABASE},
        ResultConfiguration={"OutputLocation": ATHENA_OUTPUT},
    )
    query_id = response["QueryExecutionId"]

    while True:
        result = client.get_query_execution(QueryExecutionId=query_id)
        status = result["QueryExecution"]["Status"]["State"]
        if status == "SUCCEEDED":
            break
        if status in ("FAILED", "CANCELLED"):
            reason = result["QueryExecution"]["Status"].get(
                "StateChangeReason", "Unknown error"
            )
            raise RuntimeError(reason)
        time.sleep(0.4)     

    paginator = client.get_paginator("get_query_results")
    pages = paginator.paginate(QueryExecutionId=query_id)
    columns = None
    rows = []

    for page in pages:
        result_set = page["ResultSet"]
        if columns is None:
            columns = [
                item["Name"]
                for item in result_set["ResultSetMetadata"]["ColumnInfo"]
            ]
        for row in result_set["Rows"]:
            values = [item.get("VarCharValue") for item in row["Data"]]
            while len(values) < len(columns):
                values.append(None)
            rows.append(values)

    if not rows:
        return pd.DataFrame(columns=columns)

    if rows[0] == columns:
        rows = rows[1:]

    return pd.DataFrame(rows, columns=columns)


@st.cache_data(ttl=300, show_spinner=False)
def _load_jobs(table, backend):
    df = run_athena_query(
        f"""
        SELECT
            job_id,
            title,
            company,
            location,
            salary_text,
            salary_min,
            salary_max,
            currency,
            salary_unit,
            salary_available,
            experience_months,
            experience,
            level,
            employment_type,
            industry,
            posted_date,
            expired_date,
            first_seen,
            last_seen,
            status,
            source,
            url
        FROM vn_it_job_market.{table}
        WHERE status = 'ACTIVE'
        """
    )

    if df.empty:
        return df

    for column in ("salary_min", "salary_max", "experience_months"):
        if column in df.columns:
            df[column] = pd.to_numeric(df[column], errors="coerce")

    if "salary_available" in df.columns:
        df["salary_available"] = (
            df["salary_available"].astype(str).str.lower().eq("true")
        )

    for column in ("posted_date", "expired_date", "first_seen", "last_seen"):
        if column in df.columns:
            df[column] = pd.to_datetime(df[column], errors="coerce")

    return df


@st.cache_data(ttl=300, show_spinner=False)
def _load_skills(table, backend):
    df = run_athena_query(
        f"""
        SELECT
            job_id,
            skill
        FROM vn_it_job_market.{table}
        """
    )
    if df.empty:
        return pd.DataFrame(columns=["job_id", "skill"])
    return df.dropna(subset=["skill"]).drop_duplicates(subset=["job_id", "skill"])


def load_jobs():
    backend = moderation_settings()["backend"]
    table = "itviec_active_jobs" if backend in ("s3", "dynamodb") else "itviec_current_jobs"
    return _load_jobs(table, backend)


def load_skills():
    backend = moderation_settings()["backend"]
    table = "itviec_active_job_skills" if backend in ("s3", "dynamodb") else "itviec_job_skills"
    return _load_skills(table, backend)


load_jobs.clear = _load_jobs.clear
load_skills.clear = _load_skills.clear




@st.cache_data(ttl=60, show_spinner=False)
def load_job_catalog():
    return run_athena_query("""
        SELECT job_id, title, company, location, status, url
        FROM vn_it_job_market.itviec_current_jobs
    """)


def get_job(job_id):
    # SQL string literal escaping; job existence is checked afresh before moderation.
    if not isinstance(job_id, str) or not job_id.strip() or len(job_id) > 256:
        raise ValueError("Job ID không hợp lệ.")
    escaped = job_id.replace("'", "''")
    result = run_athena_query(f"""
        SELECT job_id, title, company, location, status, url
        FROM vn_it_job_market.itviec_current_jobs
        WHERE job_id = '{escaped}'
    """)
    return result.iloc[0].to_dict() if not result.empty else None
````

## dashboard/job_actions.py

````python
"""Authenticated actions: identity is always resolved from the server session."""
from auth import current_user
from user_storage import user_store
from s3_store import StorageError
from moderation_store import get_moderation_store as ModerationStore


def perform_action(action, job_id, store=None):
    user = current_user()
    if not user:
        raise PermissionError("Bạn cần đăng nhập để thực hiện thao tác này.")
    if not isinstance(job_id, str) or not job_id.strip():
        raise ValueError("Job không hợp lệ.")
    if action not in ("save", "unsave", "apply"):
        raise ValueError("Thao tác không hợp lệ.")
    store = store or user_store()
    if action == "unsave":
        store.unsave(user["user_id"], job_id)
    else:
        # Latest moderation check; personal data stays in S3, outside the DynamoDB transaction.
        moderation = ModerationStore()
        guard = moderation.guard(job_id=job_id) if getattr(moderation, "supports_job_guard", False) else moderation.guard()
        with guard as control:
            if job_id in control["deleted_jobs"]:
                raise ValueError("Job đã bị ADMIN xóa. Không thể lưu hoặc ứng tuyển mới.")
            if action == "save":
                store.save(user["user_id"], job_id)
            else:
                return store.apply(user["user_id"], job_id)
````

## dashboard/job_components.py

````python
"""Public job details with optional login for personal actions."""
import sqlite3
from urllib.parse import urlparse

import streamlit as st

from user_storage import user_store
from s3_store import StorageError
from auth import current_user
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
        st.error(str(error))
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
        st.write(f"{label}: {job.get(field, '')}")
    url = source_url(job.get("url"))
    if url:
        st.link_button("Xem tin gốc trên ITviec", url)
    user = current_user()
    pending = st.session_state.get("pending_action")
    if pending and not user:
        st.info("Đăng nhập ở sidebar để tiếp tục. Job đang chọn sẽ được giữ lại.")
        if st.button("Hủy thao tác", key="cancel_job_action"):
            st.session_state.pending_action = None
            st.rerun()
    try:
        store = user_store() if user else None
        saved = store.is_saved(user["user_id"], job_id) if user else False
        application = store.application(user["user_id"], job_id) if user else None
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
                st.info(f"Tiếp tục: {label} cho job đang chọn.")
                if st.button(label, key="confirm_job_action", type="primary"):
                    perform_action(pending, job_id, store)
                    st.session_state.pending_action = None
                    st.session_state._job_action_notice = "Đã ghi nhận ứng tuyển." if pending == "apply" else "Đã cập nhật việc làm đã lưu."
                    st.rerun()
        notice = st.session_state.pop("_job_action_notice", None)
        if notice:
            st.success(notice)
        if application:
            st.caption(f"Đã ghi nhận: {application['applied_at']} — {application['status']}")
            if url:
                st.link_button("Tiếp tục ứng tuyển trên ITviec ↗", url)
            st.caption("Hệ thống chỉ ghi nhận lịch sử; bạn tự hoàn tất hồ sơ trên ITviec.")
    except (ModerationError, ValueError, PermissionError) as error:
        st.error(str(error))
    except (StorageError, sqlite3.Error, OSError):
        st.error("Chưa thể lưu dữ liệu cá nhân. Vui lòng thử lại; thao tác đang chọn vẫn được giữ.")
    st.divider()


def render_job_picker(filtered):
    st.subheader("Chọn job để xem chi tiết, lưu hoặc ứng tuyển")
    records = filtered.drop_duplicates("job_id").set_index("job_id")
    options = records.index.tolist()
    chosen = st.selectbox("Việc làm", options, format_func=lambda key:
                          f"{records.loc[key, 'title']} — {records.loc[key, 'company']}",
                          key="job_picker")
    if st.button("Xem chi tiết job", key="open_job"):
        st.session_state.selected_job_id = chosen
        st.session_state.pending_action = None
        st.rerun()
````

## dashboard/personal_pages.py

````python
"""Private pages, guarded before reading any user's S3 data."""
import streamlit as st

from auth import require_role
from personal_service import personal_state, update_application, update_profile, create_user
from s3_store import STATUSES, StorageError
from user_storage import user_store
from moderation_store import get_moderation_store as ModerationStore, ModerationError, is_job_deleted


def open_job(job_id):
    if is_job_deleted(job_id):
        raise ValueError("Tin này đã được gỡ khỏi hệ thống.")
    st.session_state.selected_job_id = job_id
    st.session_state.pending_action = None
    st.switch_page("market_dashboard.py")


def saved_jobs():
    user = require_role("USER", "ADMIN")
    st.title("Việc làm đã lưu")
    try:
        deleted = ModerationStore().deleted_ids()
        records = {job_id: record for job_id, record in personal_state()["saved"].items()
                   if job_id not in deleted}
        if not records:
            st.info("Bạn chưa lưu việc làm nào.")
        for job_id, record in sorted(records.items(), key=lambda pair: pair[1]["saved_at"], reverse=True):
            st.write(job_id)
            st.caption(f"Đã lưu: {record['saved_at']}")
            left, right = st.columns(2)
            if left.button("Xem job trên Dashboard", key=f"saved_open_{job_id}"):
                open_job(job_id)
            if right.button("Bỏ lưu", key=f"saved_remove_{job_id}"):
                from job_actions import perform_action
                perform_action("unsave", job_id)
                st.rerun()
    except (StorageError, PermissionError, ModerationError, ValueError) as error:
        st.error(str(error))


def application_history():
    require_role("USER", "ADMIN")
    st.title("Lịch sử ứng tuyển")
    st.caption("Đây là lịch sử bạn ghi nhận; trạng thái không được đồng bộ từ ITviec.")
    try:
        deleted = ModerationStore().deleted_ids()
        records = personal_state()["applications"]
        if not records:
            st.info("Bạn chưa ghi nhận ứng tuyển.")
        for job_id, record in sorted(records.items(), key=lambda pair: pair[1]["applied_at"], reverse=True):
            st.write(job_id)
            st.caption(f"{record['applied_at']} — {record['application_id']}")
            with st.form(f"application_{record['application_id']}"):
                status = st.selectbox("Trạng thái", STATUSES, index=STATUSES.index(record["status"]))
                if st.form_submit_button("Cập nhật trạng thái"):
                    update_application(job_id, status)
                    st.success("Đã cập nhật trạng thái.")
            if job_id in deleted:
                st.caption("Tin đã được gỡ; lịch sử ứng tuyển của bạn vẫn được giữ.")
            if st.button("Xem job trên Dashboard", key=f"application_open_{job_id}", disabled=job_id in deleted):
                open_job(job_id)
    except (StorageError, PermissionError, ValueError, ModerationError) as error:
        st.error(str(error))


def profile():
    user = require_role("USER", "ADMIN")
    st.title("Hồ sơ cá nhân")
    st.write(f"Tên đăng nhập: {user['username']}")
    st.write(f"Email: {user['email']}")
    st.caption("Tên đăng nhập, email đăng nhập và quyền do quản trị viên quản lý.")
    try:
        data = personal_state()["profile"]
        with st.form("personal_profile"):
            name = st.text_input("Tên hiển thị", value=data.get("display_name", ""), max_chars=100)
            bio = st.text_area("Giới thiệu", value=data.get("bio", ""), max_chars=2000)
            if st.form_submit_button("Lưu hồ sơ"):
                update_profile(name, bio)
                st.success("Đã lưu hồ sơ trên S3.")
    except (StorageError, PermissionError, ValueError) as error:
        st.error(str(error))


def manage_users():
    require_role("ADMIN")
    st.title("Tạo tài khoản USER")
    with st.form("admin_create_user", clear_on_submit=True):
        email = st.text_input("Email", max_chars=254)
        password = st.text_input("Mật khẩu ban đầu", type="password", max_chars=1024)
        confirmation = st.text_input("Nhập lại mật khẩu", type="password", max_chars=1024)
        submitted = st.form_submit_button("Tạo USER")
    if submitted:
        try:
            if password != confirmation:
                raise ValueError("Mật khẩu không khớp.")
            create_user(email, password, email)
            st.success("Đã tạo USER trên S3.")
        except (StorageError, ValueError) as error:
            st.error(str(error))
````

## dashboard/moderation_store.py

````python
"""Local moderation state and audit in one atomic, process-locked JSON document."""
from contextlib import contextmanager
import copy
import json
import os
from pathlib import Path
import tempfile
import threading
import time

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "data" / "control" / "job_moderation.json"
MIGRATION_MARKER = DEFAULT_PATH.with_name("moderation_s3_active.json")
_THREAD_LOCK = threading.RLock()


class ModerationError(RuntimeError):
    pass


def validate_control(data):
    if isinstance(data, dict) and data.get("schema_version") == 2:
        raise ModerationError("Control đã chuyển/đang chuyển sang DynamoDB. Tải lại ứng dụng với backend dynamodb; không ghi bản S3 cũ.")
    if (not isinstance(data, dict) or data.get("schema_version") != 1
            or not isinstance(data.get("deleted_jobs"), dict)
            or not isinstance(data.get("audit_log"), list)):
        raise ModerationError("Control không đúng cấu trúc; cần khôi phục từ bản sao lưu.")
    for job_id, record in data["deleted_jobs"].items():
        if (not isinstance(record, dict) or record.get("job_id") != job_id
                or record.get("is_deleted") is not True or record.get("status") != "DELETED"):
            raise ModerationError("Bản ghi job đã xóa không hợp lệ.")
    if any(not isinstance(event, dict) for event in data["audit_log"]):
        raise ModerationError("Audit log không hợp lệ.")
    return data


class ModerationStore:
    def __init__(self, path=DEFAULT_PATH):
        self.path = Path(path)

    def _read(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"schema_version": 1, "deleted_jobs": {}, "audit_log": []}
        except (OSError, ValueError) as error:
            raise ModerationError("Không đọc được file control. Dừng hiển thị/thao tác job để tránh bỏ qua trạng thái xóa.") from error
        return validate_control(data)

    @contextmanager
    def guard(self):
        # Same lock is used by delete/restore and by save/apply, including across processes.
        with _THREAD_LOCK:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                handle = self.path.with_suffix(".lock").open("a+b")
            except OSError as error:
                raise ModerationError("Không mở được khóa file control.") from error
            with handle:
                handle.seek(0, os.SEEK_END)
                if handle.tell() == 0:
                    handle.write(b"0")
                    handle.flush()
                deadline = time.monotonic() + 10
                while True:
                    try:
                        handle.seek(0)
                        if os.name == "nt":
                            import msvcrt
                            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                        else:
                            import fcntl
                            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except OSError as error:
                        if time.monotonic() >= deadline:
                            raise ModerationError("File control đang bận. Vui lòng thử lại.") from error
                        time.sleep(0.05)
                try:
                    if self.path.resolve() == DEFAULT_PATH.resolve() and MIGRATION_MARKER.exists():
                        raise ModerationError("Control đã chuyển sang S3. Tải lại ứng dụng; không tiếp tục ghi bản local cũ.")
                    yield self._read()
                finally:
                    handle.seek(0)
                    if os.name == "nt":
                        import msvcrt
                        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def read(self):
        with self.guard() as data:
            return copy.deepcopy(data)

    def update(self, change):
        with self.guard() as data:
            result = change(data)
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent,
                                                 prefix="moderation_", suffix=".tmp", delete=False) as output:
                    temporary = Path(output.name)
                    json.dump(data, output, ensure_ascii=False, indent=2, allow_nan=False)
                    output.flush()
                    os.fsync(output.fileno())
                os.replace(temporary, self.path)
            except (OSError, ValueError) as error:
                raise ModerationError("Không lưu được control và audit; thao tác chưa được ghi nhận.") from error
            finally:
                if temporary is not None and temporary.exists():
                    temporary.unlink()
            return result

    def deleted_ids(self):
        return set(self.read()["deleted_jobs"])

    def signature(self):
        try:
            info = self.path.stat()
            return (info.st_mtime_ns, info.st_size)
        except FileNotFoundError:
            return None


def get_moderation_store():
    from moderation_config import moderation_settings
    settings = moderation_settings()
    if settings["backend"] == "dynamodb":
        from dynamo_moderation_store import DynamoModerationStore
        return DynamoModerationStore(table=settings["dynamodb_table"], audit_table=settings["audit_table"],
            bucket=settings["s3_bucket"], prefix=settings["s3_prefix"], region=settings["region"])
    if settings["backend"] == "s3":
        from s3_moderation_store import S3ModerationStore
        return S3ModerationStore(bucket=settings["s3_bucket"], prefix=settings["s3_prefix"])
    return ModerationStore()


def is_job_deleted(job_id):
    store = get_moderation_store()
    return store.is_deleted(job_id) if hasattr(store, "is_deleted") else job_id in store.deleted_ids()


def filter_public_jobs(jobs, store=None):
    """Read control on every rerun, independently of Athena's cached job data."""
    store = store or get_moderation_store()
    ids = jobs["job_id"].tolist() if "job_id" in jobs.columns else []
    deleted = store.deleted_ids_for(ids) if hasattr(store, "deleted_ids_for") else store.deleted_ids()
    result = jobs.copy()
    if result.empty:
        return result
    result = result[result["status"] == "ACTIVE"]
    if "is_deleted" in result.columns:
        source_deleted = result["is_deleted"].fillna(False).astype(str).str.lower().isin(("true", "1"))
        result = result[~source_deleted]
    return result[~result["job_id"].isin(deleted)].copy()
````

## dashboard/job_admin_service.py

````python
"""ADMIN-only moderation service; actor identity is never accepted from the UI."""
from datetime import datetime, timedelta, timezone
import uuid

from moderation_store import get_moderation_store as ModerationStore, ModerationError

REASONS = ("Duplicate", "Invalid data", "Spam", "Wrong parsing", "Manual moderation", "Other")


def _current_admin():
    from auth import current_user
    user = current_user()
    if user is None or user["role"] != "ADMIN":
        raise PermissionError("Chỉ ADMIN được phép quản lý/xóa/khôi phục job.")
    return user


def _lookup_job(job_id):
    from job_data import get_job
    return get_job(job_id)


class JobAdminService:
    def __init__(self, store=None, lookup=None):
        self.store = store or ModerationStore()
        self.lookup = lookup or _lookup_job

    def _after_commit(self, result):
        if hasattr(self.store, "sync_projection"):
            try:
                self.store.sync_projection()
            except ModerationError:
                result["_projection_pending"] = True
        return result

    def delete_job(self, job_id, reason, details=""):
        _current_admin()
        if not isinstance(job_id, str) or not job_id.strip():
            raise ValueError("Job ID không hợp lệ.")
        if reason not in REASONS or not isinstance(details, str) or len(details) > 500:
            raise ValueError("Vui lòng chọn lý do xóa hợp lệ (ghi chú tối đa 500 ký tự).")
        if reason == "Other" and not details.strip():
            raise ValueError("Vui lòng ghi rõ lý do Other.")
        deleted = self.store.is_deleted(job_id) if hasattr(self.store, "is_deleted") else job_id in self.store.deleted_ids()
        if deleted:
            raise ValueError("Job đã bị xóa trước đó.")
        job = self.lookup(job_id)
        if job is None:
            raise ValueError("Không tìm thấy job trong dữ liệu hiện tại; chưa xóa.")
        admin = _current_admin()
        stamp = datetime.now(timezone(timedelta(hours=7))).isoformat(timespec="seconds")
        snapshot = {key: str(job.get(key) or "") for key in ("job_id", "title", "company", "location")}
        record = dict(snapshot, job_id=job_id, status="DELETED", is_deleted=True,
                      previous_status=job.get("status", "ACTIVE"), deleted_at=stamp,
                      deleted_by=admin["user_id"], reason=reason, details=details.strip())
        event = dict(event_id=str(uuid.uuid4()), action="DELETE_JOB", job_id=job_id,
            admin_user_id=admin["user_id"], timestamp=stamp, old_status=record["previous_status"],
            new_status="DELETED", reason=reason, details=details.strip(), title=record["title"], company=record["company"])
        if hasattr(self.store, "commit_delete"):
            return self._after_commit(self.store.commit_delete(record, event))
        def change(data):
            if job_id in data["deleted_jobs"]:
                raise ValueError("Job đã bị xóa bởi một phiên khác.")
            data["deleted_jobs"][job_id] = record
            data["audit_log"].append(event)
            return record
        return self.store.update(change)

    def restore_job(self, job_id):
        _current_admin()
        record = self.store.deleted_job(job_id) if hasattr(self.store, "deleted_job") else self.store.read()["deleted_jobs"].get(job_id)
        if record is None:
            raise ValueError("Job không nằm trong danh sách đã xóa.")
        job = self.lookup(job_id)
        status = job.get("status", "UNKNOWN") if job else "NOT_IN_CURRENT"
        admin = _current_admin()
        stamp = datetime.now(timezone(timedelta(hours=7))).isoformat(timespec="seconds")
        result = dict(job_id=job_id, status=status, is_deleted=False, deleted_at=None, deleted_by=None)
        event = dict(event_id=str(uuid.uuid4()), action="RESTORE_JOB", job_id=job_id,
            admin_user_id=admin["user_id"], timestamp=stamp, old_status="DELETED", new_status=status,
            reason=record["reason"], details=record.get("details", ""), title=record["title"], company=record["company"])
        if hasattr(self.store, "commit_restore"):
            return self._after_commit(self.store.commit_restore(job_id, result, event))
        def change(data):
            current = data["deleted_jobs"].pop(job_id, None)
            if current is None:
                raise ValueError("Job đã được khôi phục bởi một phiên khác.")
            data["audit_log"].append(dict(event, reason=current["reason"], details=current.get("details", ""),
                                         title=current["title"], company=current["company"]))
            return result
        return self.store.update(change)

    def get_deleted_jobs(self):
        _current_admin()
        return list(self.store.read()["deleted_jobs"].values())

    def get_audit_log(self):
        _current_admin()
        if hasattr(self.store, "list_audit"):
            return self.store.list_audit(limit=50)["records"]
        return self.store.read()["audit_log"]

    def get_audit_page(self, limit=50, cursor=None):
        _current_admin()
        if hasattr(self.store, "list_audit"):
            return self.store.list_audit(limit=limit, cursor=cursor)
        events = list(reversed(self.store.read()["audit_log"]))
        start = int(cursor or 0)
        return {"records": events[start:start + limit],
                "next_cursor": start + limit if start + limit < len(events) else None}

    def synchronize_projection(self):
        _current_admin()
        if not hasattr(self.store, "sync_projection"):
            raise ValueError("Backend này không cần xuất snapshot riêng.")
        return self.store.sync_projection()


def delete_job(job_id, reason, details=""):
    return JobAdminService().delete_job(job_id, reason, details)


def restore_job(job_id):
    return JobAdminService().restore_job(job_id)


def get_deleted_jobs():
    return JobAdminService().get_deleted_jobs()
````

## dashboard/job_management.py

````python
"""ADMIN pages: selection, confirmation, deleted jobs and audit history."""
import pandas as pd
import streamlit as st

from auth import require_role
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


@st.dialog("Xác nhận xóa job", on_dismiss=clear_delete_confirmation)
def confirm_delete(job):
    require_role("ADMIN")
    st.warning("Job sẽ bị ẩn trong hệ thống. Raw, history và dữ liệu nguồn được giữ nguyên.")
    st.write("Vị trí:", job["title"])
    st.write("Công ty:", job["company"])
    st.code(job["job_id"])
    with st.form("confirm_delete_job"):
        reason = st.selectbox("Lý do xóa", ("Chọn lý do",) + REASONS)
        details = st.text_area("Ghi chú (bắt buộc nếu chọn Other)", max_chars=500)
        confirmed = st.form_submit_button("Xác nhận xóa", type="primary")
    if confirmed:
        try:
            result = JobAdminService().delete_job(job["job_id"], reason, details)
        except (ValueError, PermissionError, ModerationError, RuntimeError) as error:
            st.error(str(error))
        else:
            clear_delete_confirmation()
            message = "Đã xóa mềm job và ghi audit log."
            if result.get("_projection_pending"):
                message += " DynamoDB đã lưu; snapshot Athena đang chờ đồng bộ và watcher sẽ thử lại."
            refresh_after_change(message)
    if st.button("Hủy", key="cancel_delete_job"):
        clear_delete_confirmation()
        st.rerun()


def deleted_jobs_section():
    require_role("ADMIN")
    records = JobAdminService().get_deleted_jobs()
    if not records:
        st.info("Chưa có job bị xóa.")
        return
    records.sort(key=lambda record: record["deleted_at"], reverse=True)
    frame = pd.DataFrame(records)
    st.dataframe(frame[["job_id", "title", "company", "location", "status", "deleted_at", "deleted_by", "reason", "details"]],
                 hide_index=True, use_container_width=True)
    selected = st.selectbox("Job cần khôi phục", records,
                            format_func=lambda job: f"{job['title']} — {job['company']} — {job['job_id']}",
                            key="deleted_job_selection")
    st.write("Lý do:", selected["reason"], selected.get("details", ""))
    if st.button("Restore / Khôi phục job", key="restore_job"):
        result = JobAdminService().restore_job(selected["job_id"])
        message = "Đã bỏ override xóa và ghi audit log."
        if result.get("_projection_pending"):
            message += " DynamoDB đã lưu; snapshot Athena đang chờ đồng bộ và watcher sẽ thử lại."
        if result["status"] != "ACTIVE":
            message += f" Trạng thái nguồn là {result['status']}; job chưa xuất hiện ở Dashboard đang tuyển."
        refresh_after_change(message)


def deleted_jobs_page():
    require_role("ADMIN")
    st.title("Deleted Jobs")
    notice = st.session_state.pop("_moderation_notice", None)
    if notice:
        st.success(notice)
    try:
        deleted_jobs_section()
    except (ValueError, PermissionError, RuntimeError, ModerationError) as error:
        st.error(str(error))
    except Exception:
        st.error("Không kiểm tra được job từ Athena; chưa khôi phục. Kiểm tra kết nối AWS rồi thử lại.")


def job_management():
    require_role("ADMIN")
    st.title("Job Management")
    st.caption("Moderation nội bộ — dữ liệu gốc và pipeline được giữ nguyên.")
    service = JobAdminService()
    if hasattr(service.store, "sync_projection"):
        if st.button("Đồng bộ snapshot Athena", key="sync_moderation_projection"):
            try:
                service.synchronize_projection()
            except (ModerationError, PermissionError, ValueError) as error:
                st.error(str(error))
            else:
                refresh_after_change("Snapshot Athena đã được đồng bộ từ DynamoDB.")
    notice = st.session_state.pop("_moderation_notice", None)
    if notice:
        st.success(notice)
    jobs_tab, deleted_tab, audit_tab = st.tabs(["Quản lý job", "Deleted Jobs", "Audit Log"])
    try:
        with jobs_tab:
            if st.button("Tải lại danh sách", key="reload_admin_jobs"):
                load_job_catalog.clear()
            deleted_ids = ModerationStore().deleted_ids()
            catalog = load_job_catalog()
            catalog = catalog[~catalog["job_id"].isin(deleted_ids)].copy()
            keyword = st.text_input("Tìm vị trí, công ty hoặc job_id", key="admin_job_search")
            locations = st.multiselect("Địa điểm", sorted(catalog["location"].dropna().unique()), key="admin_job_location")
            statuses = st.multiselect("Trạng thái", sorted(catalog["status"].dropna().unique()), key="admin_job_status")
            companies = st.multiselect("Công ty", sorted(catalog["company"].dropna().unique()), key="admin_job_company")
            if keyword:
                match = (catalog["title"].fillna("").str.contains(keyword, case=False, regex=False)
                         | catalog["company"].fillna("").str.contains(keyword, case=False, regex=False)
                         | catalog["job_id"].fillna("").str.contains(keyword, case=False, regex=False))
                catalog = catalog[match]
            for column, values in (("location", locations), ("status", statuses), ("company", companies)):
                if values:
                    catalog = catalog[catalog[column].isin(values)]
            st.dataframe(catalog[["title", "company", "location", "status", "job_id"]], hide_index=True, use_container_width=True)
            if catalog.empty:
                st.info("Không có job phù hợp.")
            else:
                records = catalog.to_dict("records")
                selected = st.selectbox("Chọn job để xem/xóa", records,
                    format_func=lambda job: f"{job['title']} — {job['company']} — {job['job_id']}", key="admin_job_selection")
                st.write("Vị trí:", selected["title"])
                st.write("Công ty:", selected["company"])
                st.write("Địa điểm:", selected["location"])
                st.write("Trạng thái nguồn:", selected["status"])
                st.code(selected["job_id"])
                if st.button("Xóa job…", type="primary", key="delete_job_start"):
                    st.session_state._admin_delete_pending = dict(selected)
        with deleted_tab:
            deleted_jobs_section()
        with audit_tab:
            cursor = st.session_state.get("_audit_cursor")
            page = JobAdminService().get_audit_page(limit=50, cursor=cursor)
            st.dataframe(pd.DataFrame(page["records"]), hide_index=True, use_container_width=True)
            stack = st.session_state.get("_audit_cursor_stack", [])
            previous, following = st.columns(2)
            if previous.button("Audit trước", disabled=not stack):
                st.session_state._audit_cursor = stack[-1]
                st.session_state._audit_cursor_stack = stack[:-1]
                st.rerun()
            if following.button("Audit tiếp", disabled=page["next_cursor"] is None):
                st.session_state._audit_cursor_stack = stack + [cursor]
                st.session_state._audit_cursor = page["next_cursor"]
                st.rerun()
    except (ValueError, PermissionError, ModerationError, RuntimeError) as error:
        st.error(str(error))
    except Exception:
        st.error("Không tải được danh sách từ Athena. Kiểm tra kết nối AWS rồi thử lại.")
    pending = st.session_state.get("_admin_delete_pending")
    if pending:
        confirm_delete(pending)
````

## dashboard/moderation_watch.py

````python
"""Detect local or S3 control updates in open sessions and invalidate Athena view caches."""
import streamlit as st
from moderation_store import get_moderation_store, ModerationError


@st.fragment(run_every=10)
def watch_moderation():
    try:
        signature = get_moderation_store().signature()
    except (ModerationError, OSError, ValueError):
        signature = "unreadable"
    previous = st.session_state.get("_moderation_signature", signature)
    if (isinstance(signature, tuple) and signature and signature[0] == "dynamodb"
            and st.session_state.get("_audit_cursor") is not None
            and not isinstance(st.session_state._audit_cursor, dict)):
        # Phase 2 used an integer offset; DynamoDB uses a typed LastEvaluatedKey.
        st.session_state.pop("_audit_cursor", None)
        st.session_state.pop("_audit_cursor_stack", None)
    st.session_state._moderation_signature = signature
    if previous != signature:
        from job_data import load_jobs, load_skills
        load_jobs.clear()
        load_skills.clear()
        st.rerun(scope="app")
````

## dashboard/admin_monitoring.py

````python
"""Read-only administrator checks; local crawl history is labelled explicitly."""
import json
from pathlib import Path
import pandas as pd
import streamlit as st

from auth import require_role
from job_data import load_job_catalog
from moderation_store import get_moderation_store as ModerationStore, ModerationError

ROOT = Path(__file__).resolve().parents[1]


def data_quality():
    require_role("ADMIN")
    st.title("Data Quality")
    st.caption("Kiểm tra tin ACTIVE trong Athena; số liệu nguồn gồm cả tin đang bị moderation ẩn.")
    try:
        catalog = load_job_catalog()
        jobs = catalog[catalog["status"] == "ACTIVE"]
        checks = [{"Kiểm tra": "Trùng job_id", "Số bản ghi": int(jobs["job_id"].duplicated().sum())}]
        for column in ("job_id", "title", "company", "location", "url"):
            missing = jobs[column].isna() | jobs[column].fillna("").astype(str).str.strip().eq("")
            checks.append({"Kiểm tra": f"Thiếu {column}", "Số bản ghi": int(missing.sum())})
        left, right = st.columns(2)
        left.metric("Tin ACTIVE từ nguồn", len(jobs))
        right.metric("Override xóa đang hiệu lực", len(ModerationStore().deleted_ids()))
        st.dataframe(pd.DataFrame(checks), hide_index=True, use_container_width=True)
    except ModerationError as error:
        st.error(str(error))
    except Exception:
        st.error("Không truy vấn được Athena. Kiểm tra kết nối AWS rồi thử lại.")


def latest_json(folder, pattern):
    files = list((ROOT / folder).glob(pattern))
    if not files:
        return None, None
    latest = max(files, key=lambda path: path.stat().st_mtime_ns)
    return latest, json.loads(latest.read_text(encoding="utf-8"))


def crawl_status():
    require_role("ADMIN")
    st.title("Crawl Status")
    st.caption("Dữ liệu kiểm tra trên máy chạy ứng dụng; không suy diễn trạng thái của crawler trên máy khác.")
    try:
        path, batch = latest_json("data/raw/itviec/batches", "itviec_batch_*.json")
        if batch:
            st.write("Batch gần nhất:", path.name)
            st.write("Crawl time:", batch.get("crawl_time"))
            columns = st.columns(3)
            columns[0].metric("Thu thập thành công", batch.get("success_count", 0))
            columns[1].metric("Thất bại", batch.get("failed_count", 0))
            columns[2].metric("Batch hoàn chỉnh", str(batch.get("batch_complete", False)))
            failed = batch.get("failed_urls", [])
            if failed:
                st.dataframe(pd.DataFrame(failed), hide_index=True, use_container_width=True)
        else:
            st.info("Chưa có batch cục bộ.")
        path, history = latest_json("data/history/itviec", "events_*.json")
        if history:
            st.subheader("Đồng bộ current gần nhất")
            st.write("Thời điểm:", history.get("processed_at"))
            summary = history.get("summary", {})
            st.dataframe(pd.DataFrame([summary]), hide_index=True, use_container_width=True)
            st.caption("EXPIRED là sự kiện pipeline; khác với DELETED do ADMIN moderation.")
    except (OSError, ValueError):
        st.error("Không đọc được log crawl/history cục bộ.")
````

## tests/test_moderation.py

````python
"""Role, persistence, restore, public visibility and concurrency regression tests."""
import importlib
import json
import multiprocessing
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
import test_auth
from job_admin_service import JobAdminService
from moderation_store import ModerationStore, ModerationError, filter_public_jobs


def write_from_process(path, job_id):
    def change(data):
        data["deleted_jobs"][job_id] = dict(job_id=job_id, status="DELETED", is_deleted=True)
        data["audit_log"].append(dict(job_id=job_id, action="DELETE_JOB"))
    ModerationStore(path).update(change)


class ModerationTests(unittest.TestCase):
    setUpClass = classmethod(test_auth.AuthenticationTests.setUpClass.__func__)

    def setUp(self):
        test_auth.AuthenticationTests.setUp(self)
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "control" / "job_moderation.json"
        self.store = ModerationStore(self.path)
        self.jobs = {"itviec_one": dict(job_id="itviec_one", title="Data Engineer", company="ABC", location="Hà Nội", status="ACTIVE"),
                     "itviec_two": dict(job_id="itviec_two", title="Python Developer", company="DEF", location="HCM", status="ACTIVE")}
        self.service = JobAdminService(self.store, lookup=lambda job_id: self.jobs.get(job_id))
        self.st.session_state.update(logged_in=True, _auth_username="admin")

    def tearDown(self):
        self.temp.cleanup()
        sys.modules.pop("job_actions", None)
        test_auth.AuthenticationTests.tearDown(self)

    def test_guest_user_and_spoofed_role_cannot_mutate_or_list(self):
        for identity in (None, "alice"):
            self.st.session_state.update(logged_in=identity is not None, _auth_username=identity, role="ADMIN")
            for operation in (lambda: self.service.delete_job("itviec_one", "Spam"),
                              lambda: self.service.restore_job("itviec_one"),
                              self.service.get_deleted_jobs, self.service.get_audit_log,
                              self.service.get_audit_page, self.service.synchronize_projection):
                with self.assertRaises(PermissionError):
                    operation()
        self.assertFalse(self.path.exists())

    def test_delete_and_restore_are_atomic_and_audited(self):
        record = self.service.delete_job("itviec_one", "Wrong parsing", "Wrong location")
        self.assertTrue(record["is_deleted"])
        self.assertEqual(record["deleted_by"], "admin")
        self.assertTrue(record["deleted_at"].endswith("+07:00"))
        self.assertEqual(ModerationStore(self.path).deleted_ids(), {"itviec_one"})
        event = self.service.get_audit_log()[0]
        self.assertEqual((event["old_status"], event["new_status"]), ("ACTIVE", "DELETED"))
        self.assertEqual(event["reason"], "Wrong parsing")
        restored = self.service.restore_job("itviec_one")
        self.assertFalse(restored["is_deleted"])
        self.assertIsNone(restored["deleted_at"])
        self.assertEqual(self.store.deleted_ids(), set())
        events = self.service.get_audit_log()
        self.assertEqual([event["action"] for event in events], ["DELETE_JOB", "RESTORE_JOB"])
        self.assertNotEqual(events[0]["event_id"], events[1]["event_id"])

    def test_invalid_missing_and_duplicate_operations_do_not_audit(self):
        for job_id, reason, details in (("missing", "Spam", ""), ("itviec_one", "", ""), ("itviec_one", "Other", "")):
            with self.assertRaises(ValueError):
                self.service.delete_job(job_id, reason, details)
        self.assertFalse(self.path.exists())
        self.service.delete_job("itviec_one", "Duplicate")
        with self.assertRaises(ValueError):
            self.service.delete_job("itviec_one", "Spam")
        with self.assertRaises(ValueError):
            self.service.restore_job("missing")
        self.assertEqual(len(self.store.read()["audit_log"]), 1)

    def test_permission_revocation_during_lookup_is_denied(self):
        def lookup(job_id):
            self.st.secrets["auth"]["users"]["admin"]["role"] = "USER"
            return self.jobs[job_id]
        service = JobAdminService(self.store, lookup)
        with self.assertRaises(PermissionError):
            service.delete_job("itviec_one", "Spam")
        self.assertFalse(self.path.exists())

    def test_crawler_cannot_resurrect_deleted_job_and_restore_respects_source(self):
        import pandas as pd
        original = pd.DataFrame(list(self.jobs.values()))
        self.service.delete_job("itviec_one", "Manual moderation")
        self.assertEqual(filter_public_jobs(original, self.store)["job_id"].tolist(), ["itviec_two"])
        # A new crawler snapshot says ACTIVE again; the durable override still wins.
        recrawled = pd.DataFrame(list(self.jobs.values()))
        self.assertEqual(filter_public_jobs(recrawled, ModerationStore(self.path))["job_id"].tolist(), ["itviec_two"])
        self.jobs["itviec_one"]["status"] = "EXPIRED"
        restored = self.service.restore_job("itviec_one")
        self.assertEqual(restored["status"], "EXPIRED")
        self.assertEqual(filter_public_jobs(pd.DataFrame(list(self.jobs.values())), self.store)["job_id"].tolist(), ["itviec_two"])
        self.assertEqual(original.iloc[0]["status"], "ACTIVE")

    def test_restore_missing_job_does_not_invent_source_record(self):
        self.service.delete_job("itviec_one", "Spam")
        del self.jobs["itviec_one"]
        result = self.service.restore_job("itviec_one")
        self.assertEqual(result["status"], "NOT_IN_CURRENT")
        self.assertEqual(self.service.get_audit_log()[-1]["new_status"], "NOT_IN_CURRENT")

    def test_source_status_and_is_deleted_are_respected(self):
        import pandas as pd
        jobs = pd.DataFrame([
            dict(job_id="active", status="ACTIVE", is_deleted="false"),
            dict(job_id="hidden", status="ACTIVE", is_deleted=True),
            dict(job_id="expired", status="EXPIRED", is_deleted=False),
        ])
        self.assertEqual(filter_public_jobs(jobs, self.store)["job_id"].tolist(), ["active"])

    def test_stale_save_apply_blocked_but_unsave_allowed(self):
        from activity_store import ActivityStore
        sys.modules.pop("job_actions", None)
        actions = importlib.import_module("job_actions")
        personal = ActivityStore(Path(self.temp.name) / "activity.sqlite3")
        personal.save("alice", "itviec_one")
        self.service.delete_job("itviec_one", "Spam")
        self.st.session_state.update(logged_in=True, _auth_username="alice")
        with patch.object(actions, "ModerationStore", return_value=self.store):
            for action in ("save", "apply"):
                with self.assertRaises(ValueError):
                    actions.perform_action(action, "itviec_one", personal)
            self.assertIsNone(personal.application("alice", "itviec_one"))
            actions.perform_action("unsave", "itviec_one", personal)
            self.assertFalse(personal.is_saved("alice", "itviec_one"))

    def test_corrupt_control_fails_closed_and_is_not_overwritten(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("invalid-json", encoding="utf-8")
        with self.assertRaises(ModerationError):
            self.service.delete_job("itviec_one", "Spam")
        self.assertEqual(self.path.read_text(), "invalid-json")

    def test_failed_atomic_write_keeps_previous_state_and_audit(self):
        self.service.delete_job("itviec_one", "Spam")
        before = self.path.read_bytes()
        with patch("moderation_store.os.replace", side_effect=OSError("disk error")):
            with self.assertRaises(ModerationError):
                self.service.delete_job("itviec_two", "Spam")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(list(self.path.parent.glob("*.tmp")))

    def test_cross_process_writers_keep_all_records_and_events(self):
        context = multiprocessing.get_context("spawn")
        processes = [context.Process(target=write_from_process, args=(str(self.path), f"job_{index}")) for index in range(4)]
        try:
            for process in processes:
                process.start()
            for process in processes:
                process.join(15)
                self.assertEqual(process.exitcode, 0)
            data = self.store.read()
            self.assertEqual(len(data["deleted_jobs"]), 4)
            self.assertEqual(len(data["audit_log"]), 4)
        finally:
            for process in processes:
                if process.is_alive():
                    process.terminate()
                    process.join()


if __name__ == "__main__":
    unittest.main()
````

## tests/ui_moderation_smoke.py

````python
"""Real Streamlit dialog smoke test with a temporary control file and no AWS writes."""
from pathlib import Path
import sys
import tempfile
import types

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
import pandas as pd
from streamlit.testing.v1 import AppTest
from moderation_store import ModerationStore, filter_public_jobs
from job_admin_service import JobAdminService

fixture = types.ModuleType("moderation_fixture")
fixture.temp = tempfile.TemporaryDirectory()
fixture.store = ModerationStore(Path(fixture.temp.name) / "job_moderation.json")
fixture.jobs = {
    "itviec_one": dict(job_id="itviec_one", title="Data Engineer", company="ABC", location="Hà Nội", status="ACTIVE", url="https://itviec.com/it-jobs/test"),
    "itviec_two": dict(job_id="itviec_two", title="Python Developer", company="DEF", location="HCM", status="ACTIVE", url="https://itviec.com/it-jobs/test2"),
}
fixture.actor = dict(user_id="admin-1", role="ADMIN", username="admin", email="admin@example.com")
fixture.service = JobAdminService(fixture.store, lambda job_id: fixture.jobs.get(job_id))
sys.modules["moderation_fixture"] = fixture
source = '''
import streamlit as st
import pandas as pd
import auth
import job_management as page
from types import SimpleNamespace
from moderation_fixture import actor, jobs, store, service
auth.current_user = lambda: actor
page.JobAdminService = lambda: service
page.ModerationStore = lambda: store
page.load_job_catalog = lambda: pd.DataFrame(list(jobs.values()))
page.load_job_catalog.clear = lambda: None
page.load_jobs = SimpleNamespace(clear=lambda: None)
page.load_skills = SimpleNamespace(clear=lambda: None)
page.job_management()
'''
try:
    app = AppTest.from_string(source).run()
    assert not app.exception, [error.message for error in app.exception]
    app.button(key="delete_job_start").click().run()
    assert not app.exception, [error.message for error in app.exception]
    assert not fixture.store.path.exists(), "First click must not delete"
    app.button(key="cancel_delete_job").click().run()
    assert not fixture.store.path.exists(), "Cancel must not delete"
    app.button(key="delete_job_start").click().run()
    next(widget for widget in app.selectbox if widget.label == "Lý do xóa").select("Spam")
    next(widget for widget in app.button if widget.label == "Xác nhận xóa").click().run()
    assert not app.exception, [error.message for error in app.exception]
    assert fixture.store.deleted_ids() == {"itviec_one"}
    assert len(fixture.store.read()["audit_log"]) == 1
    visible = filter_public_jobs(pd.DataFrame(list(fixture.jobs.values())), fixture.store)
    assert visible["job_id"].tolist() == ["itviec_two"]
    assert any("Đã xóa mềm" in item.value for item in app.success)
    app.button(key="restore_job").click().run()
    assert not app.exception, [error.message for error in app.exception]
    assert fixture.store.deleted_ids() == set()
    assert len(fixture.store.read()["audit_log"]) == 2
    assert len(filter_public_jobs(pd.DataFrame(list(fixture.jobs.values())), fixture.store)) == 2
    before = fixture.store.path.read_bytes()
    fixture.actor = dict(user_id="user-1", role="USER", username="user", email="user@example.com")
    denied = AppTest.from_string(source).run()
    assert not denied.exception
    assert denied.error
    assert not any(button.key == "delete_job_start" for button in denied.button)
    assert fixture.store.path.read_bytes() == before
    print("MODERATION_UI_OK: confirmation, cancellation, delete, audit, public filtering, restore and USER denial")
finally:
    fixture.temp.cleanup()
    sys.modules.pop("moderation_fixture", None)
````

## utils/export_soft_delete_source.py

````python
"""Export current Phase 3 source without credentials, backups or runtime control data."""
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ".gitignore", "requirements.txt",
    "dashboard/app.py", "dashboard/auth.py", "dashboard/market_dashboard.py",
    "dashboard/job_data.py", "dashboard/job_actions.py", "dashboard/job_components.py",
    "dashboard/personal_pages.py", "dashboard/moderation_store.py",
    "dashboard/job_admin_service.py", "dashboard/job_management.py",
    "dashboard/moderation_watch.py", "dashboard/admin_monitoring.py",
    "tests/test_moderation.py", "tests/ui_moderation_smoke.py",
    "utils/export_soft_delete_source.py",
    "dashboard/moderation_config.py", "dashboard/s3_moderation_store.py",
    "dashboard/athena_admin.py", "dashboard/deploy_moderation_phase2.py",
    "dashboard/verify_moderation_athena.py", "tests/test_s3_moderation.py", "tests/test_activity.py",
    "sql/create_itviec_moderation_table.sql", "sql/create_itviec_deleted_jobs_view.sql",
    "sql/create_itviec_active_jobs_view.sql", "sql/create_itviec_active_skills_view.sql",
    "config/moderation_iam_policy.json", ".streamlit/secrets.toml.example",
    "dashboard/dynamo_codec.py", "dashboard/dynamo_moderation_store.py",
    "dashboard/moderation_projection.py", "dashboard/deploy_moderation_phase3.py",
    "dashboard/verify_dynamo_transactions.py", "tests/fake_dynamo.py",
    "tests/test_dynamo_moderation.py", "tests/test_dynamo_migration.py",
    "sql/create_itviec_moderation_v3_table.sql", "sql/create_itviec_deleted_jobs_v3_view.sql",
    "sql/create_itviec_active_jobs_v3_view.sql", "sql/create_itviec_active_skills_v3_view.sql",
    "sql/alias_itviec_deleted_jobs_v3.sql", "sql/alias_itviec_active_jobs_v3.sql",
    "sql/alias_itviec_active_job_skills_v3.sql", "config/moderation_dynamodb_iam_policy.json",
]

if __name__ == "__main__":
    target = ROOT / "docs" / "SOFT_DELETE_PHASE3_FULL_CODE.md"
    sections = ["# Full code — Soft delete Phase 3\n\nCurrent full source/config files for Phase 3 in the existing project.\n"]
    for name in FILES:
        path = ROOT / name
        language = {".py": "python", ".sql": "sql", ".json": "json"}.get(path.suffix, "text")
        sections.append(f"\n## {name}\n\n````{language}\n{path.read_text(encoding='utf-8-sig').rstrip()}\n````\n")
    target.write_text("".join(sections), encoding="utf-8")
    archive = ROOT / "docs" / "soft_delete_phase3_source.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for name in FILES + ["docs/SOFT_DELETE.md", "docs/SOFT_DELETE_PHASE2.md", "docs/SOFT_DELETE_PHASE3.md", "AUTHENTICATION.md"]:
            bundle.write(ROOT / name, arcname=name)
    print("Exported", len(FILES), "source/config files; credentials and runtime control data excluded.")
````

## dashboard/moderation_config.py

````python
"""DynamoDB is the production default; legacy stores remain explicit migration options."""
from s3_store import BUCKET


def moderation_settings():
    defaults = {"backend": "dynamodb", "s3_bucket": BUCKET, "s3_prefix": "control/moderation/",
                "dynamodb_table": "vn-it-job-market-moderation",
                "audit_table": "vn-it-job-market-moderation-audit", "region": "ap-southeast-1"}
    try:
        import streamlit as st
        from streamlit.errors import StreamlitSecretNotFoundError
    except ImportError:
        return defaults
    try:
        configured = st.secrets.get("moderation", {})
    except (StreamlitSecretNotFoundError, FileNotFoundError):
        return defaults
    result = dict(defaults, **dict(configured))
    if result["backend"] not in ("local", "s3", "dynamodb"):
        raise ValueError("moderation.backend phải là local, s3 hoặc dynamodb.")
    return result
````

## dashboard/s3_moderation_store.py

````python
"""S3 moderation state shared directly with Athena, with atomic state/audit CAS writes."""
from contextlib import contextmanager
import copy
import json

from moderation_store import ModerationStore, ModerationError, DEFAULT_PATH, validate_control

STATE_FILE = "job_moderation.json"


def error_code(error):
    return str(getattr(error, "response", {}).get("Error", {}).get("Code", ""))


class S3ModerationStore:
    def __init__(self, client=None, bucket=None, prefix="control/moderation/"):
        from s3_store import BUCKET
        self.bucket = bucket or BUCKET
        self.prefix = prefix.strip("/") + "/"
        self.key = self.prefix + STATE_FILE
        if client is None:
            try:
                import boto3
                from botocore.config import Config
                client = boto3.Session(region_name="ap-southeast-1").client("s3", config=Config(
                    connect_timeout=5, read_timeout=10, retries={"max_attempts": 2, "mode": "standard"}))
            except Exception as error:
                raise ModerationError("Không khởi tạo được kết nối moderation S3.") from error
        self.client = client
        # Serializes Save/Apply with moderation on the same host; cross-host state uses ETags.
        self._local_gate = ModerationStore(DEFAULT_PATH.with_name("s3_moderation_gate.json"))

    def _storage_error(self, error):
        code = error_code(error)
        if code in ("ExpiredToken", "ExpiredTokenException", "RequestExpired"):
            return ModerationError("Phiên AWS hết hạn. Gia hạn aws login rồi bấm Kết nối lại AWS.")
        if code in ("NoSuchKey", "404"):
            return ModerationError("Control S3 chưa tồn tại. Dừng hiển thị/thao tác job; cần chạy triển khai Phase 2.")
        return ModerationError("Không truy cập được control S3; dừng hiển thị/thao tác job để bảo vệ trạng thái xóa.")

    def read_version(self):
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=self.key)
            body = response["Body"]
            try:
                data = json.loads(body.read())
            finally:
                body.close()
            return validate_control(data), response["ETag"]
        except ModerationError:
            raise
        except Exception as error:
            raise self._storage_error(error) from error

    def read(self):
        return copy.deepcopy(self.read_version()[0])

    def signature(self):
        try:
            return self.client.head_object(Bucket=self.bucket, Key=self.key)["ETag"]
        except Exception as error:
            raise self._storage_error(error) from error

    @contextmanager
    def guard(self):
        with self._local_gate.guard():
            yield self.read()

    def update(self, change):
        with self._local_gate.guard():
            for _ in range(5):
                data, etag = self.read_version()
                result = change(data)
                validate_control(data)
                try:
                    # One line is required by Hive JSON SerDe. This is the exact object Athena reads.
                    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
                    self.client.put_object(Bucket=self.bucket, Key=self.key, Body=payload.encode("utf-8"),
                        ContentType="application/json", ServerSideEncryption="AES256", IfMatch=etag)
                    return result
                except Exception as error:
                    if error_code(error) not in ("PreconditionFailed", "ConditionalRequestConflict", "412", "409"):
                        raise self._storage_error(error) from error
            raise ModerationError("Control vừa bị cập nhật ở phiên khác. Vui lòng thử lại; không ghi đè dữ liệu mới.")

    def deleted_ids(self):
        return set(self.read()["deleted_jobs"])


def initialize_shared_control(client, bucket, prefix, local_data):
    """Create once; never overwrite a distinct remote control during migration."""
    store = S3ModerationStore(client=client, bucket=bucket, prefix=prefix)
    data = validate_control(copy.deepcopy(local_data))
    try:
        payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
        client.put_object(Bucket=bucket, Key=store.key, Body=payload.encode("utf-8"),
                          ContentType="application/json", ServerSideEncryption="AES256", IfNoneMatch="*")
    except Exception as error:
        if error_code(error) not in ("PreconditionFailed", "ConditionalRequestConflict", "412", "409"):
            raise store._storage_error(error) from error
        existing = store.read()
        if (data["deleted_jobs"] or data["audit_log"]) and existing != data:
            raise ModerationError("Local và S3 có control khác nhau. Dừng migration, không ghi đè hoặc tự gộp audit.")
        return existing
    return store.read()
````

## dashboard/athena_admin.py

````python
"""Small CLI Athena executor with a deadline, used for provisioning and read-only checks."""
import time

DATABASE = "vn_it_job_market"


def execute_athena(client, sql, bucket, timeout=120):
    query_id = client.start_query_execution(QueryString=sql,
        QueryExecutionContext={"Database": DATABASE},
        ResultConfiguration={"OutputLocation": f"s3://{bucket}/control/athena-results/"})["QueryExecutionId"]
    deadline = time.monotonic() + timeout
    while True:
        info = client.get_query_execution(QueryExecutionId=query_id)["QueryExecution"]["Status"]
        if info["State"] == "SUCCEEDED":
            break
        if info["State"] in ("FAILED", "CANCELLED"):
            raise RuntimeError(f"Athena {query_id}: {info.get('StateChangeReason', info['State'])}")
        if time.monotonic() > deadline:
            client.stop_query_execution(QueryExecutionId=query_id)
            raise TimeoutError(f"Athena query timed out: {query_id}")
        time.sleep(0.4)
    pages = client.get_paginator("get_query_results").paginate(QueryExecutionId=query_id)
    rows, columns, first_row = [], None, True
    for page in pages:
        result = page["ResultSet"]
        if columns is None:
            columns = [column["Name"] for column in result["ResultSetMetadata"]["ColumnInfo"]]
        for row in result["Rows"]:
            values = [cell.get("VarCharValue") for cell in row["Data"]]
            values += [None] * (len(columns) - len(values))
            if first_row and values == columns:
                first_row = False
                continue
            first_row = False
            rows.append(dict(zip(columns, values)))
    return rows
````

## dashboard/deploy_moderation_phase2.py

````python
"""Provision Phase 2 control + Athena views, then activate S3 mode without losing local audit."""
import argparse
import base64
from contextlib import nullcontext
from datetime import datetime, timezone
import json
import hashlib
import os
from pathlib import Path
import re
import tempfile
import tomllib

from athena_admin import DATABASE, execute_athena
from moderation_store import ModerationStore, ModerationError, DEFAULT_PATH, MIGRATION_MARKER, validate_control
from s3_moderation_store import S3ModerationStore, initialize_shared_control, error_code
from s3_store import BUCKET

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "control/moderation/"
SQL_FILES = (
    ("itviec_moderation_control", "create_itviec_moderation_table.sql"),
    ("itviec_deleted_jobs", "create_itviec_deleted_jobs_view.sql"),
    ("itviec_active_jobs", "create_itviec_active_jobs_view.sql"),
    ("itviec_active_job_skills", "create_itviec_active_skills_view.sql"),
)


def atomic_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as output:
            name = Path(output.name)
            output.write(text)
            output.flush()
            os.fsync(output.fileno())
        try:
            os.replace(name, path)
        except PermissionError:
            if path.name != "secrets.toml" or not path.exists():
                raise
            # Some Windows file watchers deny replacement but allow writing the file.
            # Back up the existing secrets before this limited config-only fallback.
            backup = path.with_name("secrets.toml.phase2.bak")
            if not backup.exists():
                with backup.open("x", encoding="utf-8") as output:
                    output.write(path.read_text(encoding="utf-8-sig"))
            with path.open("w", encoding="utf-8") as output:
                output.write(text)
                output.flush()
                os.fsync(output.fileno())
    finally:
        if name and name.exists():
            name.unlink()


def activate_config(bucket, prefix):
    path = ROOT / ".streamlit" / "secrets.toml"
    text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    section = ("[moderation]\nbackend = \"s3\"\n"
               f"s3_bucket = {json.dumps(bucket)}\ns3_prefix = {json.dumps(prefix)}\n")
    pattern = r"(?ms)^\[moderation\][^\n]*\n.*?(?=^\[|\Z)"
    if re.search(pattern, text):
        text = re.sub(pattern, lambda match: section + "\n", text)
    else:
        text = text.rstrip() + "\n\n" + section
    tomllib.loads(text)
    atomic_text(path, text)


def normalized_sql(sql):
    # Preserve literal case/spacing. Athena's rendered SQL gets a separate checksum.
    return sql.replace("\r\n", "\n").strip().rstrip(";")


def sql_fingerprint(sql):
    return hashlib.sha256(normalized_sql(sql).encode("utf-8")).hexdigest()


def mark_view_owned(glue, name, sql, owner="vn-it-job-market-phase2"):
    table = glue.get_table(DatabaseName=DATABASE, Name=name)["Table"]
    encoded = table["ViewOriginalText"].removeprefix("/* Presto View: ").removesuffix(" */")
    rendered = json.loads(base64.b64decode(encoded))["originalSql"]
    fields = glue.meta.service_model.operation_model("UpdateTable").input_shape.members["TableInput"].members
    payload = {key: value for key, value in table.items() if key in fields}
    payload["Parameters"] = dict(table.get("Parameters", {}),
        moderation_owner=owner, moderation_sql_sha256=sql_fingerprint(sql),
        moderation_rendered_sha256=sql_fingerprint(rendered))
    glue.update_table(DatabaseName=DATABASE, TableInput=payload)


def verify_existing_table(glue, name, sql, bucket, prefix):
    try:
        table = glue.get_table(DatabaseName=DATABASE, Name=name)["Table"]
    except Exception as error:
        if error_code(error) == "EntityNotFoundException":
            return
        raise
    if name == "itviec_moderation_control":
        descriptor = table.get("StorageDescriptor", {})
        if (descriptor.get("Location", "").rstrip("/") != f"s3://{bucket}/{prefix}".rstrip("/")
                or descriptor.get("SerdeInfo", {}).get("SerializationLibrary") != "org.apache.hive.hcatalog.data.JsonSerDe"
                or table.get("Parameters", {}).get("moderation_owner") != "vn-it-job-market-phase2"):
            raise RuntimeError(f"Table {name} đã tồn tại nhưng không thuộc cấu hình Phase 2 này. Không ghi đè.")
    else:
        parameters = table.get("Parameters", {})
        encoded = table.get("ViewOriginalText", "")
        try:
            token = encoded.removeprefix("/* Presto View: ").removesuffix(" */")
            original = json.loads(base64.b64decode(token))["originalSql"]
        except (ValueError, KeyError, UnicodeError) as error:
            raise RuntimeError(f"View {name} đã tồn tại với định dạng khác. Không ghi đè.") from error
        if (parameters.get("moderation_owner") == "vn-it-job-market-phase2"
                and parameters.get("moderation_sql_sha256") == sql_fingerprint(sql)
                and parameters.get("moderation_rendered_sha256") == sql_fingerprint(original)):
            return
        expected = re.sub(r"(?is)^\s*CREATE\s+(?:OR\s+REPLACE\s+)?VIEW\s+\S+\s+AS\s+", "", sql)
        if normalized_sql(original) != normalized_sql(expected):
            raise RuntimeError(f"View {name} đã tồn tại với SQL khác. Không tự ghi đè.")


def verify_views(athena, bucket, state):
    def count(sql):
        rows = execute_athena(athena, sql, bucket)
        return int(rows[0]["n"])
    control_rows = count("SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_moderation_control WHERE schema_version=1 AND deleted_jobs IS NOT NULL")
    if control_rows != 1:
        raise RuntimeError("Athena không đọc được đúng một control record; chưa kích hoạt.")
    deleted = count("SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_deleted_jobs")
    if deleted != len(state["deleted_jobs"]):
        raise RuntimeError("Deleted view không khớp control S3; chưa kích hoạt.")
    source = count("SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_current_jobs WHERE status='ACTIVE'")
    visible = count("SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_active_jobs")
    hidden = count("""SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_current_jobs j
        WHERE j.status='ACTIVE' AND EXISTS (SELECT 1 FROM vn_it_job_market.itviec_deleted_jobs d WHERE d.job_id=j.job_id)""")
    leaks = count("""SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_active_jobs j
        INNER JOIN vn_it_job_market.itviec_deleted_jobs d ON d.job_id=j.job_id""")
    execute_athena(athena, "SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_active_job_skills", bucket)
    if leaks or source != visible + hidden:
        raise RuntimeError("View active không khớp nguồn/control; chưa kích hoạt.")
    print("VERIFIED", json.dumps(dict(control_rows=control_rows, deleted=deleted, source_active=source, public_active=visible, hidden=hidden, leaked=leaks)))


def deploy(bucket=BUCKET, prefix=PREFIX):
    import boto3
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", bucket) or prefix != PREFIX:
        raise ValueError("Deployment này chỉ hỗ trợ prefix control/moderation/ và tên bucket S3 hợp lệ.")
    session = boto3.Session(region_name="ap-southeast-1")
    s3, athena, glue = (session.client(service) for service in ("s3", "athena", "glue"))
    block = s3.get_public_access_block(Bucket=bucket)["PublicAccessBlockConfiguration"]
    if not all(block.get(key) for key in ("BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets")):
        raise RuntimeError("Bucket cần bật đầy đủ Block Public Access trước khi triển khai.")
    objects = s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix)
    allowed = {prefix, prefix + "job_moderation.json"}
    for page in objects:
        if any(item["Key"] not in allowed for item in page.get("Contents", [])):
            raise RuntimeError("Prefix moderation chứa file khác; dừng để tránh Athena đọc nhầm.")
    previously_migrated = MIGRATION_MARKER.exists()
    if previously_migrated:
        marker = json.loads(MIGRATION_MARKER.read_text(encoding="utf-8"))
        if marker.get("bucket") != bucket or marker.get("prefix") != prefix:
            raise RuntimeError("Máy đã migration sang vùng S3 khác; dừng triển khai.")
    context = nullcontext(None) if previously_migrated else ModerationStore(DEFAULT_PATH).guard()
    with context as local:
        store = S3ModerationStore(client=s3, bucket=bucket, prefix=prefix)
        if previously_migrated:
            state = store.read()  # Never recreate empty state after a previous migration.
        else:
            state = initialize_shared_control(s3, bucket, prefix, validate_control(local))
        print("S3_CONTROL_READY", f"s3://{bucket}/{store.key}", "deleted", len(state["deleted_jobs"]), "audit", len(state["audit_log"]))
        for name, filename in SQL_FILES:
            sql = (ROOT / "sql" / filename).read_text(encoding="utf-8-sig").replace("{{BUCKET}}", bucket).replace("{{PREFIX}}", prefix)
            verify_existing_table(glue, name, sql, bucket, prefix)
            execute_athena(athena, sql, bucket)
            if name != "itviec_moderation_control":
                mark_view_owned(glue, name, sql)
            print("ATHENA_READY", name)
        verify_views(athena, bucket, store.read())
        marker = dict(bucket=bucket, prefix=prefix, migrated_at=datetime.now(timezone.utc).isoformat())
        atomic_text(MIGRATION_MARKER, json.dumps(marker, ensure_ascii=False, indent=2))
        activate_config(bucket, prefix)
    print("PHASE2_ACTIVATED: S3 control + Athena active views; raw/history/parquet unchanged")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket", default=BUCKET)
    args = parser.parse_args()
    deploy(bucket=args.bucket)
````

## dashboard/verify_moderation_athena.py

````python
"""Verify nonempty Hive JSON moderation parsing using owned temporary AWS resources."""
from pathlib import Path
import uuid

from athena_admin import execute_athena, DATABASE
from s3_moderation_store import initialize_shared_control, error_code
from s3_store import BUCKET


def verify_nonempty_json():
    import boto3
    session = boto3.Session(region_name="ap-southeast-1")
    s3, glue, athena = (session.client(service) for service in ("s3", "glue", "athena"))
    token = uuid.uuid4().hex
    name = "itviec_moderation_check_" + token
    prefix = f"control/moderation-verification/{token}/"
    key = prefix + "job_moderation.json"
    location = f"s3://{BUCKET}/{prefix}"
    try:
        glue.get_table(DatabaseName=DATABASE, Name=name)
    except Exception as error:
        if error_code(error) != "EntityNotFoundException":
            raise
    else:
        raise RuntimeError("Temporary table unexpectedly exists; no overwrite allowed.")
    sample = {
        "schema_version": 1,
        "deleted_jobs": {"phase2_synthetic_job": dict(job_id="phase2_synthetic_job", title="Kiểm tra JSON", company="Synthetic",
            location="Hồ Chí Minh", status="DELETED", is_deleted=True, previous_status="ACTIVE",
            deleted_at="2026-10-27T10:00:00+07:00", deleted_by="deployment-verification", reason="Manual moderation",
            details="line 1\nline 2")},
        "audit_log": [dict(event_id=token, action="DELETE_JOB", job_id="phase2_synthetic_job")],
    }
    created_object, created_table = False, False
    try:
        initialize_shared_control(s3, BUCKET, prefix, sample)
        created_object = True
        sql = (Path(__file__).resolve().parents[1] / "sql" / "create_itviec_moderation_table.sql").read_text(encoding="utf-8-sig")
        sql = sql.replace("itviec_moderation_control", name).replace("{{BUCKET}}", BUCKET).replace("{{PREFIX}}", prefix)
        execute_athena(athena, sql, BUCKET)
        created_table = True
        rows = execute_athena(athena, f"""SELECT job_key AS job_id, entry.title AS title,
            entry.is_deleted AS is_deleted, entry.reason AS reason, entry.details AS details
            FROM {DATABASE}.{name} CROSS JOIN UNNEST(deleted_jobs) AS t(job_key, entry)""", BUCKET)
        if len(rows) != 1 or rows[0]["job_id"] != "phase2_synthetic_job" or rows[0]["is_deleted"] != "true":
            raise RuntimeError("Athena failed to parse a nonempty moderation record.")
        if rows[0]["title"] != "Kiểm tra JSON" or rows[0]["details"] != "line 1\nline 2":
            raise RuntimeError("Athena JSON Unicode/newline fields were not preserved.")
        print("NONEMPTY_HIVE_JSON_OK: map, struct, boolean, Unicode and escaped newline")
    finally:
        if created_table:
            table = glue.get_table(DatabaseName=DATABASE, Name=name)["Table"]
            if table.get("StorageDescriptor", {}).get("Location", "").rstrip("/") != location.rstrip("/"):
                raise RuntimeError("Temporary table location changed; refusing cleanup.")
            execute_athena(athena, f"DROP TABLE {DATABASE}.{name}", BUCKET)
        if created_object:
            # Exact key created for this verification, never the real moderation control or job datasets.
            s3.delete_object(Bucket=BUCKET, Key=key)
        print("OWNED_TEMP_RESOURCES_CLEANED")


if __name__ == "__main__":
    verify_nonempty_json()
````

## tests/test_s3_moderation.py

````python
"""S3 moderation: CAS, migration preservation, failure handling and shared state."""
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from moderation_store import ModerationStore, ModerationError, filter_public_jobs, get_moderation_store
from s3_moderation_store import S3ModerationStore, initialize_shared_control
from test_s3_store import FakeS3, S3Error

BUCKET = "test-bucket"
PREFIX = "control/moderation/"
EMPTY = {"schema_version": 1, "deleted_jobs": {}, "audit_log": []}


def add_deleted(data, job_id):
    data["deleted_jobs"][job_id] = dict(job_id=job_id, title="Engineer", company="ABC", location="HCM",
        status="DELETED", is_deleted=True, previous_status="ACTIVE", deleted_at="2026-10-27T10:00:00+07:00",
        deleted_by="admin-id", reason="Spam", details="")
    data["audit_log"].append(dict(event_id=job_id, action="DELETE_JOB", job_id=job_id))


class FakeS3WithHead(FakeS3):
    def head_object(self, Bucket, Key):
        if self.fail:
            raise S3Error("AccessDenied")
        if Key not in self.objects:
            raise S3Error("404")
        return {"ETag": self.objects[Key][1]}


class S3ModerationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.client = FakeS3WithHead()
        self.first = S3ModerationStore(self.client, BUCKET, PREFIX)
        self.second = S3ModerationStore(self.client, BUCKET, PREFIX)
        self.first._local_gate = ModerationStore(Path(self.temp.name) / "host1.json")
        self.second._local_gate = ModerationStore(Path(self.temp.name) / "host2.json")
        initialize_shared_control(self.client, BUCKET, PREFIX, EMPTY)

    def tearDown(self):
        self.temp.cleanup()

    def test_migration_retains_deleted_records_and_audit(self):
        local = copy.deepcopy(EMPTY)
        add_deleted(local, "itviec_local")
        client = FakeS3WithHead()
        migrated = initialize_shared_control(client, BUCKET, PREFIX, local)
        self.assertEqual(migrated, local)
        self.assertEqual(initialize_shared_control(client, BUCKET, PREFIX, local), local)
        self.assertEqual(initialize_shared_control(client, BUCKET, PREFIX, EMPTY), local)
        self.assertEqual(local["audit_log"][0]["event_id"], "itviec_local")

    def test_conflicting_migration_does_not_overwrite_remote(self):
        self.first.update(lambda data: add_deleted(data, "itviec_remote"))
        before = copy.deepcopy(self.client.objects)
        local = copy.deepcopy(EMPTY)
        add_deleted(local, "itviec_local")
        with self.assertRaises(ModerationError):
            initialize_shared_control(self.client, BUCKET, PREFIX, local)
        self.assertEqual(self.client.objects, before)

    def test_cross_host_conflict_keeps_both_tombstones_and_audit(self):
        self.client.before_put = lambda: self.second.update(lambda data: add_deleted(data, "itviec_two"))
        self.first.update(lambda data: add_deleted(data, "itviec_one"))
        self.assertEqual(self.second.deleted_ids(), {"itviec_one", "itviec_two"})
        self.assertEqual(len(self.first.read()["audit_log"]), 2)
        raw = self.client.objects[self.first.key][0].decode()
        self.assertEqual(len(raw.splitlines()), 1)
        self.assertEqual(set(self.client.objects), {self.first.key})

    def test_delete_restore_service_uses_one_shared_document(self):
        from job_admin_service import JobAdminService
        job = dict(job_id="itviec_one", title="Engineer", company="ABC", location="HCM", status="ACTIVE")
        service = JobAdminService(self.first, lookup=lambda job_id: job)
        with patch("job_admin_service._current_admin", return_value=dict(user_id="admin-id", role="ADMIN")):
            service.delete_job("itviec_one", "Spam")
            self.assertEqual(self.second.deleted_ids(), {"itviec_one"})
            stamp = self.second.signature()
            service.restore_job("itviec_one")
            self.assertEqual(self.second.deleted_ids(), set())
            self.assertNotEqual(stamp, self.second.signature())
        self.assertEqual([event["action"] for event in self.second.read()["audit_log"]], ["DELETE_JOB", "RESTORE_JOB"])

    def test_missing_denied_and_corrupt_control_fail_closed(self):
        self.client.fail = True
        with self.assertRaises(ModerationError):
            self.first.read()
        self.client.fail = False
        del self.client.objects[self.first.key]
        with self.assertRaises(ModerationError):
            self.first.update(lambda data: add_deleted(data, "itviec_one"))
        self.assertNotIn(self.first.key, self.client.objects)
        self.client.objects[self.first.key] = (b"invalid-json", "corrupt")
        with self.assertRaises(ModerationError):
            self.first.read()
        self.assertEqual(self.client.objects[self.first.key][0], b"invalid-json")

    def test_configured_factory_and_public_filter_use_s3(self):
        import pandas as pd
        self.first.update(lambda data: add_deleted(data, "itviec_one"))
        settings = dict(backend="s3", s3_bucket=BUCKET, s3_prefix=PREFIX)
        with patch("moderation_config.moderation_settings", return_value=settings), patch("s3_moderation_store.S3ModerationStore", return_value=self.second):
            self.assertIs(get_moderation_store(), self.second)
            jobs = pd.DataFrame([dict(job_id="itviec_one", status="ACTIVE"), dict(job_id="itviec_two", status="ACTIVE")])
            self.assertEqual(filter_public_jobs(jobs)["job_id"].tolist(), ["itviec_two"])

    def test_migration_marker_blocks_a_preexisting_local_writer(self):
        import moderation_store
        path = Path(self.temp.name) / "old_control.json"
        marker = path.with_name("migration_marker.json")
        local = ModerationStore(path)
        local.update(lambda data: None)
        before = path.read_bytes()
        marker.write_text("{}")
        with patch.object(moderation_store, "DEFAULT_PATH", path), patch.object(moderation_store, "MIGRATION_MARKER", marker):
            with self.assertRaises(ModerationError):
                local.update(lambda data: add_deleted(data, "itviec_stale"))
        self.assertEqual(path.read_bytes(), before)

    def test_activation_preserves_auth_and_other_toml_sections(self):
        import tomllib
        import deploy_moderation_phase2 as deployment
        root = Path(self.temp.name)
        secrets = root / ".streamlit" / "secrets.toml"
        secrets.parent.mkdir()
        secrets.write_text('[auth]\nbackend="s3"\nallow_registration=true\n[moderation]\nbackend="local"\n[other]\nkeep="value"\n')
        with patch.object(deployment, "ROOT", root):
            deployment.activate_config(BUCKET, PREFIX)
        config = tomllib.loads(secrets.read_text())
        self.assertTrue(config["auth"]["allow_registration"])
        self.assertEqual(config["other"]["keep"], "value")
        self.assertEqual(config["moderation"]["backend"], "s3")
        self.assertEqual(config["moderation"]["s3_bucket"], BUCKET)

    def test_windows_config_fallback_preserves_a_backup(self):
        import tomllib
        import deploy_moderation_phase2 as deployment
        root = Path(self.temp.name)
        secrets = root / ".streamlit" / "secrets.toml"
        secrets.parent.mkdir()
        original = '[auth]\nbackend="s3"\nallow_registration=true\n'
        secrets.write_text(original)
        with patch.object(deployment, "ROOT", root), patch.object(deployment.os, "replace", side_effect=PermissionError("Windows watcher")):
            deployment.activate_config(BUCKET, PREFIX)
        self.assertEqual(tomllib.loads(secrets.read_text())["moderation"]["backend"], "s3")
        self.assertEqual(secrets.with_name("secrets.toml.phase2.bak").read_text(), original)

    def test_owned_table_normalizes_aws_location_without_trailing_slash(self):
        from unittest.mock import Mock
        import deploy_moderation_phase2 as deployment
        glue = Mock()
        glue.get_table.return_value = {"Table": {
            "StorageDescriptor": {"Location": f"s3://{BUCKET}/{PREFIX}".rstrip("/"),
                "SerdeInfo": {"SerializationLibrary": "org.apache.hive.hcatalog.data.JsonSerDe"}},
            "Parameters": {"moderation_owner": "vn-it-job-market-phase2"}}}
        deployment.verify_existing_table(glue, "itviec_moderation_control", "unused", BUCKET, PREFIX)
        glue.get_table.return_value["Table"]["StorageDescriptor"]["Location"] = "s3://other-bucket/"
        with self.assertRaises(RuntimeError):
            deployment.verify_existing_table(glue, "itviec_moderation_control", "unused", BUCKET, PREFIX)

    def test_view_fingerprint_supports_athena_formatting_without_adopting_other_views(self):
        from unittest.mock import Mock
        import base64
        import deploy_moderation_phase2 as deployment
        glue = Mock()
        desired = "CREATE OR REPLACE VIEW vn_it_job_market.test_view AS SELECT 1 AS n"
        original = base64.b64encode(json.dumps({"originalSql": "SELECT 1 n"}).encode()).decode()
        glue.get_table.return_value = {"Table": {"Parameters": {}, "ViewOriginalText": "/* Presto View: " + original + " */"}}
        with self.assertRaises(RuntimeError):
            deployment.verify_existing_table(glue, "test_view", desired, BUCKET, PREFIX)
        glue.get_table.return_value["Table"]["Parameters"] = {
            "moderation_owner": "vn-it-job-market-phase2", "moderation_sql_sha256": deployment.sql_fingerprint(desired),
            "moderation_rendered_sha256": deployment.sql_fingerprint("SELECT 1 n")}
        deployment.verify_existing_table(glue, "test_view", desired, BUCKET, PREFIX)
        changed = base64.b64encode(json.dumps({"originalSql": "SELECT 2 n"}).encode()).decode()
        glue.get_table.return_value["Table"]["ViewOriginalText"] = "/* Presto View: " + changed + " */"
        with self.assertRaises(RuntimeError):
            deployment.verify_existing_table(glue, "test_view", desired, BUCKET, PREFIX)


if __name__ == "__main__":
    unittest.main()
````

## tests/test_activity.py

````python
"""Persistence, isolation, idempotency, and authenticated action tests."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from activity_store import ActivityStore
from moderation_store import ModerationStore
import test_auth


class ActivityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "activity.sqlite3"
        self.store = ActivityStore(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_save_is_persistent_and_unique(self):
        self.store.save("alice", "job-1")
        self.store.save("alice", "job-1")
        self.assertTrue(ActivityStore(self.path).is_saved("alice", "job-1"))
        with self.store.connection() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM saved_jobs").fetchone()[0], 1)

    def test_users_are_isolated(self):
        self.store.save("alice", "job-1")
        self.store.unsave("bob", "job-1")
        self.assertTrue(self.store.is_saved("alice", "job-1"))
        self.assertFalse(self.store.is_saved("bob", "job-1"))
        self.store.unsave("alice", "job-1")
        self.assertFalse(self.store.is_saved("alice", "job-1"))

    def test_application_double_click_does_not_duplicate(self):
        first = self.store.apply("alice", "job-1")
        second = ActivityStore(self.path).apply("alice", "job-1")
        self.assertEqual(first, second)
        self.assertEqual(first["status"], "APPLIED")
        self.assertIn("+00:00", first["applied_at"])
        self.assertIsNone(self.store.application("bob", "job-1"))
        self.assertNotEqual(self.store.apply("bob", "job-1")["application_id"], first["application_id"])


class ActionAuthorizationTests(test_auth.AuthenticationTests):
    def test_actions_require_server_session(self):
        import importlib
        sys.modules.pop("job_actions", None)
        actions = importlib.import_module("job_actions")
        with tempfile.TemporaryDirectory() as directory, patch.object(actions, "ModerationStore") as control_factory:
            control_factory.return_value = ModerationStore(Path(directory) / "test_control.json")
            store = ActivityStore(Path(directory) / "activity.sqlite3")
            for action in ("save", "unsave", "apply"):
                with self.assertRaises(PermissionError):
                    actions.perform_action(action, "job-1", store)
            self.assertTrue(self.auth.login("alice", self.password))
            self.st.session_state.user_id = "bob"
            actions.perform_action("save", "job-1", store)
            self.assertTrue(store.is_saved("alice", "job-1"))
            self.assertFalse(store.is_saved("bob", "job-1"))
            record = actions.perform_action("apply", "job-1", store)
            self.assertEqual(record["user_id"], "alice")
            with self.assertRaises(ValueError):
                actions.perform_action("delete_everything", "job-1", store)
            self.auth.logout()
            with self.assertRaises(PermissionError):
                actions.perform_action("apply", "job-1", store)
        sys.modules.pop("job_actions", None)

    def test_guest_action_preserves_job_and_requests_login(self):
        import importlib
        sys.modules.pop("job_actions", None)
        sys.modules.pop("job_components", None)
        components = importlib.import_module("job_components")
        self.auth.init_session()
        self.st.rerun = lambda: None
        components.request_action("apply", "job-123")
        self.assertEqual(self.st.session_state.selected_job_id, "job-123")
        self.assertEqual(self.st.session_state.pending_action, "apply")
        self.assertTrue(self.auth.login("alice", self.password))
        self.assertEqual(self.st.session_state.selected_job_id, "job-123")
        self.assertEqual(self.st.session_state.pending_action, "apply")
        for url in ("javascript:alert(1)", "https://itviec.com.evil.test/job", None):
            self.assertIsNone(components.source_url(url))
        self.assertEqual(components.source_url("https://itviec.com/it-jobs/example"), "https://itviec.com/it-jobs/example")
        sys.modules.pop("job_actions", None)
        sys.modules.pop("job_components", None)


if __name__ == "__main__":
    unittest.main()
````

## sql/create_itviec_moderation_table.sql

````sql
CREATE EXTERNAL TABLE IF NOT EXISTS vn_it_job_market.itviec_moderation_control (
    schema_version INT,
    deleted_jobs MAP<STRING, STRUCT<
        job_id:STRING,
        title:STRING,
        company:STRING,
        location:STRING,
        status:STRING,
        is_deleted:BOOLEAN,
        previous_status:STRING,
        deleted_at:STRING,
        deleted_by:STRING,
        reason:STRING,
        details:STRING
    >>
)
ROW FORMAT SERDE 'org.apache.hive.hcatalog.data.JsonSerDe'
STORED AS TEXTFILE
LOCATION 's3://{{BUCKET}}/{{PREFIX}}'
TBLPROPERTIES ('classification'='json', 'moderation_owner'='vn-it-job-market-phase2');
````

## sql/create_itviec_deleted_jobs_view.sql

````sql
CREATE OR REPLACE VIEW vn_it_job_market.itviec_deleted_jobs AS
SELECT
    job_key AS job_id,
    entry.title,
    entry.company,
    entry.location,
    entry.status,
    entry.is_deleted,
    entry.previous_status,
    entry.deleted_at,
    entry.deleted_by,
    entry.reason,
    entry.details
FROM vn_it_job_market.itviec_moderation_control
CROSS JOIN UNNEST(deleted_jobs) AS t(job_key, entry)
WHERE schema_version = 1
    AND entry.is_deleted = true
    AND entry.status = 'DELETED';
````

## sql/create_itviec_active_jobs_view.sql

````sql
CREATE OR REPLACE VIEW vn_it_job_market.itviec_active_jobs AS
SELECT j.*
FROM vn_it_job_market.itviec_current_jobs j
WHERE j.status = 'ACTIVE'
    AND (
        SELECT COUNT(*)
        FROM vn_it_job_market.itviec_moderation_control
        WHERE schema_version = 1 AND deleted_jobs IS NOT NULL
    ) = 1
    AND NOT EXISTS (
        SELECT 1
        FROM vn_it_job_market.itviec_deleted_jobs d
        WHERE d.job_id = j.job_id
    );
````

## sql/create_itviec_active_skills_view.sql

````sql
CREATE OR REPLACE VIEW vn_it_job_market.itviec_active_job_skills AS
SELECT job_id, title, company, location, level, experience, posted_date, status, skill
FROM vn_it_job_market.itviec_active_jobs
CROSS JOIN UNNEST(skills) AS t(skill);
````

## config/moderation_iam_policy.json

````json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ListModerationControl",
      "Effect": "Allow",
      "Action": "s3:ListBucket",
      "Resource": "arn:aws:s3:::vn-it-job-market-data-381924757765-ap-southeast-1-an",
      "Condition": {"StringLike": {"s3:prefix": ["control/moderation/", "control/moderation/*"]}}
    },
    {
      "Sid": "ReadWriteModerationControl",
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject"],
      "Resource": "arn:aws:s3:::vn-it-job-market-data-381924757765-ap-southeast-1-an/control/moderation/job_moderation.json"
    },
    {
      "Sid": "ReadModerationViewMetadata",
      "Effect": "Allow",
      "Action": ["glue:GetDatabase", "glue:GetTable", "glue:GetPartitions"],
      "Resource": [
        "arn:aws:glue:ap-southeast-1:381924757765:catalog",
        "arn:aws:glue:ap-southeast-1:381924757765:database/vn_it_job_market",
        "arn:aws:glue:ap-southeast-1:381924757765:table/vn_it_job_market/itviec_moderation_control",
        "arn:aws:glue:ap-southeast-1:381924757765:table/vn_it_job_market/itviec_deleted_jobs",
        "arn:aws:glue:ap-southeast-1:381924757765:table/vn_it_job_market/itviec_active_jobs",
        "arn:aws:glue:ap-southeast-1:381924757765:table/vn_it_job_market/itviec_active_job_skills"
      ]
    }
  ]
}
````

## .streamlit/secrets.toml.example

````text
# All accounts and personal data are stored in the existing S3 bucket.
# AWS credentials are resolved through boto3 (IAM role / AWS profile / environment).
# Do not put account passwords in this file.
[auth]
allow_registration = true
backend = "s3"
s3_bucket = "vn-it-job-market-data-381924757765-ap-southeast-1-an"
s3_prefix = "users/"

[moderation]
backend = "dynamodb"
s3_bucket = "vn-it-job-market-data-381924757765-ap-southeast-1-an"
s3_prefix = "control/moderation/"
dynamodb_table = "vn-it-job-market-moderation"
audit_table = "vn-it-job-market-moderation-audit"
region = "ap-southeast-1"
````

## dashboard/dynamo_codec.py

````python
"""JSON-only DynamoDB wire values for the moderation schema (no binary or sets)."""
from decimal import Decimal


def encode(value):
    if value is None:
        return {"NULL": True}
    if isinstance(value, bool):
        return {"BOOL": value}
    if isinstance(value, str):
        return {"S": value}
    if isinstance(value, int):
        return {"N": str(value)}
    if isinstance(value, (float, Decimal)):
        return {"N": str(value)}
    if isinstance(value, list):
        return {"L": [encode(item) for item in value]}
    if isinstance(value, dict):
        return {"M": {key: encode(item) for key, item in value.items()}}
    raise TypeError("Moderation data must contain JSON values only.")


def decode(value):
    if "NULL" in value:
        return None
    if "S" in value:
        return value["S"]
    if "BOOL" in value:
        return value["BOOL"]
    if "N" in value:
        number = Decimal(value["N"])
        return int(number) if number == number.to_integral_value() else float(number)
    if "L" in value:
        return [decode(item) for item in value["L"]]
    if "M" in value:
        return {key: decode(item) for key, item in value["M"].items()}
    raise ValueError("Unsupported DynamoDB value in moderation data.")


def encode_item(item):
    return {key: encode(value) for key, value in item.items()}


def decode_item(item):
    return {key: decode(value) for key, value in item.items()}
````

## dashboard/dynamo_moderation_store.py

````python
"""Strongly consistent moderation state and atomic, append-only audit transactions."""
from contextlib import contextmanager
import copy
import hashlib
import time

from dynamo_codec import encode_item, decode_item
from moderation_store import ModerationStore, ModerationError, DEFAULT_PATH, validate_control
from s3_moderation_store import error_code
from s3_store import BUCKET

STATE_TABLE = "vn-it-job-market-moderation"
AUDIT_TABLE = "vn-it-job-market-moderation-audit"
META_KEY = "META#CONTROL"
PROJECT = "vn-it-job-market"


class DynamoModerationStore:
    supports_job_guard = True

    def __init__(self, client=None, s3_client=None, table=STATE_TABLE, audit_table=AUDIT_TABLE,
                 bucket=BUCKET, prefix="control/moderation/", region="ap-southeast-1"):
        if client is None or s3_client is None:
            try:
                import boto3
                from botocore.config import Config
                session = boto3.Session(region_name=region)
                config = Config(connect_timeout=5, read_timeout=10, retries={"max_attempts": 2, "mode": "standard"})
                client = client or session.client("dynamodb", config=config)
                s3_client = s3_client or session.client("s3", config=config)
            except Exception as error:
                raise ModerationError("Không khởi tạo được kết nối moderation DynamoDB.") from error
        self.client, self.s3_client = client, s3_client
        self.table, self.audit_table = table, audit_table
        self.bucket, self.prefix = bucket, prefix.strip("/") + "/"
        self._local_gate = ModerationStore(DEFAULT_PATH.with_name("dynamo_moderation_gate.json"))
        self.projection_pending = False

    def _get(self, table, key):
        try:
            item = self.client.get_item(TableName=table, Key=encode_item(key), ConsistentRead=True).get("Item")
            return decode_item(item) if item else None
        except Exception as error:
            raise ModerationError("Không đọc được moderation DynamoDB. Kiểm tra kết nối/quyền AWS; không dùng control cũ.") from error

    def metadata(self):
        meta = self._get(self.table, {"record_id": META_KEY})
        if (not meta or meta.get("project") != PROJECT or meta.get("schema_version") != 1
                or meta.get("status") != "READY" or not isinstance(meta.get("revision"), int)
                or meta.get("audit_table") != self.audit_table
                or meta.get("projection_bucket") != self.bucket
                or meta.get("projection_prefix") != self.prefix):
            raise ModerationError("Moderation DynamoDB chưa sẵn sàng/khác cấu hình. Dừng thao tác job.")
        return meta

    def deleted_job(self, job_id):
        self.metadata()
        item = self._get(self.table, {"record_id": "JOB#" + job_id})
        return copy.deepcopy(item["payload"]) if item and item.get("is_deleted") is True else None

    def is_deleted(self, job_id):
        return self.deleted_job(job_id) is not None

    def snapshot(self):
        for _ in range(4):
            meta = self.metadata()
            rows, cursor = [], None
            try:
                while True:
                    kwargs = dict(TableName=self.table, ConsistentRead=True,
                        FilterExpression="begins_with(record_id, :prefix) AND #deleted = :yes",
                        ExpressionAttributeNames={"#deleted": "is_deleted"},
                        ExpressionAttributeValues=encode_item({":prefix": "JOB#", ":yes": True}))
                    if cursor:
                        kwargs["ExclusiveStartKey"] = cursor
                    page = self.client.scan(**kwargs)
                    rows.extend(decode_item(item) for item in page.get("Items", []))
                    cursor = page.get("LastEvaluatedKey")
                    if not cursor:
                        break
            except Exception as error:
                raise ModerationError("Không đọc được snapshot moderation DynamoDB.") from error
            latest = self.metadata()
            if latest["revision"] != meta["revision"]:
                continue
            deleted = {row["payload"]["job_id"]: row["payload"] for row in rows}
            if len(deleted) != meta["deleted_count"]:
                raise ModerationError("Số tombstone DynamoDB không khớp metadata. Không xuất snapshot thiếu dữ liệu.")
            result = dict(schema_version=1, deleted_jobs=deleted, audit_log=[],
                          revision=meta["revision"], audit_count=meta["audit_count"], migration_id=meta["migration_id"])
            return validate_control(result)
        raise ModerationError("Moderation đang thay đổi liên tục. Vui lòng thử lại.")

    def read(self):
        # Audit is paginated separately, never copied into every state read.
        return self.snapshot()

    def deleted_ids(self):
        return set(self.snapshot()["deleted_jobs"])

    def deleted_ids_for(self, job_ids):
        ids = list(dict.fromkeys(job_ids))
        for _ in range(4):
            meta = self.metadata()
            before = meta["revision"]
            if meta["deleted_count"] == 0:
                if self.metadata()["revision"] == before:
                    return set()
                continue
            deleted = set()
            try:
                for start in range(0, len(ids), 100):
                    request = {self.table: {"Keys": [encode_item({"record_id": "JOB#" + job_id}) for job_id in ids[start:start + 100]], "ConsistentRead": True}}
                    for attempt in range(5):
                        response = self.client.batch_get_item(RequestItems=request)
                        for item in response.get("Responses", {}).get(self.table, []):
                            row = decode_item(item)
                            if row.get("is_deleted") is True:
                                deleted.add(row["payload"]["job_id"])
                        request = response.get("UnprocessedKeys", {})
                        if not request:
                            break
                        time.sleep(0.05 * (attempt + 1))
                    if request:
                        raise ModerationError("DynamoDB chưa xử lý hết batch; không dùng kết quả thiếu.")
            except ModerationError:
                raise
            except Exception as error:
                raise ModerationError("Không kiểm tra được trạng thái job từ DynamoDB.") from error
            if self.metadata()["revision"] == before:
                return deleted
        raise ModerationError("Moderation đang thay đổi. Tải lại danh sách để kiểm tra trạng thái mới.")

    @contextmanager
    def guard(self, job_id=None):
        with self._local_gate.guard():
            if job_id is None:
                yield self.snapshot()
            else:
                record = self.deleted_job(job_id)
                yield {"deleted_jobs": {job_id: record} if record else {}}

    def list_audit(self, limit=50, cursor=None):
        self.metadata()
        if not 1 <= limit <= 100:
            raise ValueError("Audit page size must be between 1 and 100.")
        kwargs = dict(TableName=self.audit_table, ConsistentRead=True, Limit=limit,
                      KeyConditionExpression="event_group = :group",
                      ExpressionAttributeValues=encode_item({":group": "AUDIT"}), ScanIndexForward=False)
        if cursor:
            kwargs["ExclusiveStartKey"] = cursor
        try:
            response = self.client.query(**kwargs)
            items = [decode_item(item) for item in response.get("Items", [])]
            return {"records": [dict(row["event"], revision=row["revision"]) for row in items],
                    "next_cursor": response.get("LastEvaluatedKey")}
        except Exception as error:
            raise ModerationError("Không đọc được audit DynamoDB.") from error

    def _commit(self, job_id, payload, event, deleted):
        with self._local_gate.guard():
            for attempt in range(5):
                meta = self.metadata()
                old = self._get(self.table, {"record_id": "JOB#" + job_id})
                was_deleted = bool(old and old.get("is_deleted"))
                if deleted == was_deleted:
                    raise ValueError("Job đã bị xóa." if deleted else "Job không nằm trong danh sách đã xóa.")
                if not deleted:
                    previous = old["payload"]
                    event = dict(event, reason=previous["reason"], details=previous.get("details", ""),
                                 title=previous["title"], company=previous["company"])
                revision = meta["revision"] + 1
                event_key = f"{revision:020d}#{event['event_id']}"
                state = dict(record_id="JOB#" + job_id, version=revision, is_deleted=deleted, payload=payload)
                audit = dict(event_group="AUDIT", event_key=event_key, revision=revision, event=event)
                condition = "attribute_not_exists(record_id)" if old is None else "#version = :old"
                job_put = dict(TableName=self.table, Item=encode_item(state), ConditionExpression=condition)
                if old is not None:
                    job_put.update(ExpressionAttributeNames={"#version": "version"},
                                   ExpressionAttributeValues=encode_item({":old": old["version"]}))
                transactions = [
                    {"Update": dict(TableName=self.table, Key=encode_item({"record_id": META_KEY}),
                        UpdateExpression="SET #rev = :new, deleted_count = :dc, audit_count = :ac, updated_at = :ts",
                        ConditionExpression="#status = :ready AND #rev = :old",
                        ExpressionAttributeNames={"#rev": "revision", "#status": "status"},
                        ExpressionAttributeValues=encode_item({":new": revision, ":dc": meta["deleted_count"] + (1 if deleted else -1),
                            ":ac": meta["audit_count"] + 1, ":ts": event["timestamp"], ":ready": "READY", ":old": meta["revision"]}))},
                    {"Put": job_put},
                    {"Put": dict(TableName=self.audit_table, Item=encode_item(audit),
                                 ConditionExpression="attribute_not_exists(event_group) AND attribute_not_exists(event_key)")},
                ]
                token = hashlib.sha256(f"{event['event_id']}:{meta['revision']}".encode()).hexdigest()[:36]
                try:
                    self.client.transact_write_items(TransactItems=transactions, ClientRequestToken=token)
                    return payload
                except Exception as error:
                    # Resolve a lost success response without adding the event a second time.
                    existing = self._get(self.audit_table, {"event_group": "AUDIT", "event_key": event_key})
                    if existing and existing["event"].get("event_id") == event["event_id"]:
                        return payload
                    if error_code(error) not in ("TransactionCanceledException", "TransactionConflictException", "ConditionalCheckFailedException"):
                        raise ModerationError("Transaction moderation/audit thất bại; không ghi trạng thái đơn lẻ.") from error
                    time.sleep(0.05 * (attempt + 1))
            raise ModerationError("Job đang được quản trị ở phiên khác. Vui lòng tải lại.")

    def commit_delete(self, record, event):
        return self._commit(record["job_id"], record, event, True)

    def commit_restore(self, job_id, result, event):
        return self._commit(job_id, result, event, False)

    def sync_projection(self):
        from moderation_projection import sync_projection
        return sync_projection(self)

    def signature(self):
        revision = self.metadata()["revision"]
        try:
            published = self.sync_projection()
        except ModerationError:
            published = "pending"
        return ("dynamodb", revision, published)
````

## dashboard/moderation_projection.py

````python
"""Publish a revisioned DynamoDB snapshot to S3 for Athena; never publish old over new."""
import json
from moderation_store import ModerationError
from s3_moderation_store import error_code


def sync_projection(store):
    key = store.prefix + "job_moderation.json"
    for _ in range(5):
        meta = store.metadata()
        try:
            head = store.s3_client.head_object(Bucket=store.bucket, Key=key)
            headers = head.get("Metadata", {})
            if (headers.get("moderation_backend") == "dynamodb"
                    and headers.get("moderation_table") == store.table
                    and headers.get("moderation_revision") == str(meta["revision"])):
                return f"{meta['revision']}:{head['ETag']}"
        except Exception as error:
            if error_code(error) not in ("404", "NoSuchKey"):
                raise ModerationError("Không kiểm tra được snapshot Athena trên S3.") from error
        snapshot = store.snapshot()
        etag, existing = None, None
        try:
            response = store.s3_client.get_object(Bucket=store.bucket, Key=key)
            etag = response["ETag"]
            body = response["Body"]
            try:
                try:
                    existing = json.loads(body.read())
                except (ValueError, UnicodeError):
                    existing = None  # DynamoDB is authoritative and can repair a corrupt projection.
            finally:
                body.close()
        except Exception as error:
            if error_code(error) not in ("404", "NoSuchKey"):
                raise ModerationError("Không đọc được snapshot S3 để đồng bộ.") from error
        if (isinstance(existing, dict) and existing.get("backend") == "DYNAMODB"
                and existing.get("source_table") == store.table
                and existing.get("revision", -1) > snapshot["revision"]):
            # A publisher from another host already committed a newer snapshot.
            continue
        projection = dict(schema_version=2, backend="DYNAMODB", revision=snapshot["revision"],
            source_table=store.table, audit_table=store.audit_table, migration_id=snapshot["migration_id"],
            deleted_jobs=snapshot["deleted_jobs"], audit_log=[])
        condition = {"IfMatch": etag} if etag else {"IfNoneMatch": "*"}
        try:
            response = store.s3_client.put_object(Bucket=store.bucket, Key=key,
                Body=(json.dumps(projection, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8"),
                ContentType="application/json", ServerSideEncryption="AES256",
                Metadata={"moderation_backend": "dynamodb", "moderation_table": store.table,
                          "moderation_revision": str(snapshot["revision"])}, **condition)
        except Exception as error:
            if error_code(error) in ("412", "409", "PreconditionFailed", "ConditionalRequestConflict"):
                continue
            raise ModerationError("Đã có trạng thái DynamoDB nhưng snapshot Athena đang chờ đồng bộ S3.") from error
        if store.metadata()["revision"] != snapshot["revision"]:
            continue
        return f"{snapshot['revision']}:{(response or {}).get('ETag', '')}"
    raise ModerationError("Projection đang có cập nhật đồng thời; watcher sẽ thử đồng bộ lại.")
````

## dashboard/deploy_moderation_phase3.py

````python
"""Provision and migrate moderation to DynamoDB without losing old S3 control/audit."""
import argparse
import base64
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import time
import tomllib
import uuid

from athena_admin import execute_athena, DATABASE
from deploy_moderation_phase2 import atomic_text, mark_view_owned, sql_fingerprint, verify_existing_table, PREFIX
from dynamo_codec import encode_item, decode_item
from dynamo_moderation_store import DynamoModerationStore, META_KEY, PROJECT, STATE_TABLE, AUDIT_TABLE
from moderation_store import validate_control, ModerationError, DEFAULT_PATH
from s3_moderation_store import error_code
from s3_store import BUCKET

ROOT = Path(__file__).resolve().parents[1]
OWNER = "vn-it-job-market-phase3"
SQL_FILES = (
    ("itviec_moderation_control_v3", "create_itviec_moderation_v3_table.sql"),
    ("itviec_deleted_jobs_v3", "create_itviec_deleted_jobs_v3_view.sql"),
    ("itviec_active_jobs_v3", "create_itviec_active_jobs_v3_view.sql"),
    ("itviec_active_job_skills_v3", "create_itviec_active_skills_v3_view.sql"),
)
ALIASES = (
    ("itviec_deleted_jobs", "alias_itviec_deleted_jobs_v3.sql", "create_itviec_deleted_jobs_view.sql"),
    ("itviec_active_jobs", "alias_itviec_active_jobs_v3.sql", "create_itviec_active_jobs_view.sql"),
    ("itviec_active_job_skills", "alias_itviec_active_job_skills_v3.sql", "create_itviec_active_skills_view.sql"),
)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def get_item(client, table, key):
    item = client.get_item(TableName=table, Key=encode_item(key), ConsistentRead=True).get("Item")
    return decode_item(item) if item else None


def provision_table(client, name, audit=False, protect=True):
    schema = [{"AttributeName": "event_group" if audit else "record_id", "KeyType": "HASH"}]
    if audit:
        schema.append({"AttributeName": "event_key", "KeyType": "RANGE"})
    purpose = "moderation-audit" if audit else "moderation-state"
    try:
        table = client.describe_table(TableName=name)["Table"]
        tags = {tag["Key"]: tag["Value"] for tag in client.list_tags_of_resource(ResourceArn=table["TableArn"]).get("Tags", [])}
        if tags.get("Project") != PROJECT or tags.get("Purpose") != purpose or table["KeySchema"] != schema:
            raise RuntimeError(f"Existing DynamoDB table {name} has a different owner/schema; refusing overwrite.")
    except Exception as error:
        if error_code(error) != "ResourceNotFoundException":
            raise
        client.create_table(TableName=name, KeySchema=schema,
            AttributeDefinitions=[{"AttributeName": key["AttributeName"], "AttributeType": "S"} for key in schema],
            BillingMode="PAY_PER_REQUEST", DeletionProtectionEnabled=protect,
            Tags=[{"Key": "Project", "Value": PROJECT}, {"Key": "Purpose", "Value": purpose}])
        print("DYNAMODB_CREATING", name, flush=True)
    deadline = time.monotonic() + 180
    while True:
        table = client.describe_table(TableName=name)["Table"]
        if table["TableStatus"] == "ACTIVE":
            break
        if time.monotonic() > deadline:
            raise TimeoutError(f"DynamoDB table not active: {name}")
        time.sleep(1)
    if protect and not table.get("DeletionProtectionEnabled"):
        client.update_table(TableName=name, DeletionProtectionEnabled=True)
    if protect:
        backup_deadline = time.monotonic() + 180
        waiting = False
        while True:
            try:
                client.update_continuous_backups(TableName=name, PointInTimeRecoverySpecification={"PointInTimeRecoveryEnabled": True})
                break
            except Exception as error:
                if error_code(error) != "ContinuousBackupsUnavailableException" or time.monotonic() > backup_deadline:
                    raise
                if not waiting:
                    print("DYNAMODB_WAITING_FOR_BACKUP_SERVICE", name, flush=True)
                    waiting = True
                time.sleep(2)
        while True:
            backup = client.describe_continuous_backups(TableName=name)["ContinuousBackupsDescription"]
            if backup.get("PointInTimeRecoveryDescription", {}).get("PointInTimeRecoveryStatus") == "ENABLED":
                break
            if time.monotonic() > backup_deadline:
                raise TimeoutError(f"DynamoDB PITR not enabled: {name}")
            time.sleep(1)
    print("DYNAMODB_READY", name, flush=True)


def read_s3(client, key):
    response = client.get_object(Bucket=BUCKET, Key=key)
    body = response["Body"]
    try:
        raw = body.read()
    finally:
        body.close()
    return raw, response["ETag"]


def put_once(client, table, item):
    try:
        client.put_item(TableName=table, Item=encode_item(item),
                        ConditionExpression="attribute_not_exists(event_group)" if "event_group" in item else "attribute_not_exists(record_id)")
    except Exception as error:
        if error_code(error) != "ConditionalCheckFailedException":
            raise
        key = {key: item[key] for key in (("event_group", "event_key") if "event_group" in item else ("record_id",))}
        if get_item(client, table, key) != item:
            raise RuntimeError("Existing DynamoDB item differs from migration seed; refusing overwrite.") from error


def seed_audit(event, index, digest):
    suffix = hashlib.sha256(f"{digest}:{index}".encode()).hexdigest()
    return dict(event_group="AUDIT", event_key=f"{index + 1:020d}#{suffix}",
                revision=index + 1, event=copy.deepcopy(event), migration_id=digest)


def freeze_source(s3, ddb, table, audit_table):
    key = PREFIX + "job_moderation.json"
    for _ in range(5):
        raw, etag = read_s3(s3, key)
        source = json.loads(raw)
        if source.get("schema_version") == 2:
            if source.get("backend") == "DYNAMODB_MIGRATING":
                migration = source["migration"]
            elif source.get("backend") == "DYNAMODB":
                meta = get_item(ddb, table, {"record_id": META_KEY})
                if not meta or source.get("migration_id") != meta.get("migration_id"):
                    raise RuntimeError("DynamoDB migration metadata missing or mismatched; no fallback to an old backup.")
                migration = dict(id=meta["migration_id"], source_digest=meta["source_digest"], backup_key=meta["source_backup_key"],
                                 table=table, audit_table=meta["audit_table"], started_at=meta["migration_started_at"])
            else:
                raise RuntimeError("Unknown moderation schema 2 backend.")
            if migration["table"] != table or migration["audit_table"] != audit_table:
                raise RuntimeError("Source already targets different DynamoDB tables.")
            original, _ = read_s3(s3, migration["backup_key"])
            if hashlib.sha256(original).hexdigest() != migration["source_digest"]:
                raise RuntimeError("Migration backup checksum mismatch.")
            return validate_control(json.loads(original)), migration
        validate_control(source)
        # Check item size and JSON validity before fencing live writers.
        for value in list(source["deleted_jobs"].values()) + source["audit_log"]:
            if len(json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")) > 300_000:
                raise RuntimeError("A moderation/audit item is too large for DynamoDB migration.")
        digest = hashlib.sha256(raw).hexdigest()
        backup_key = f"control/moderation-backups/phase2-{digest}.json"
        try:
            s3.put_object(Bucket=BUCKET, Key=backup_key, Body=raw, ContentType="application/json",
                          ServerSideEncryption="AES256", IfNoneMatch="*")
        except Exception as error:
            if error_code(error) != "PreconditionFailed":
                raise
            existing, _ = read_s3(s3, backup_key)
            if existing != raw:
                raise RuntimeError("Backup key exists with different bytes.") from error
        migration = dict(id=str(uuid.uuid4()), source_digest=digest, backup_key=backup_key,
                         table=table, audit_table=audit_table, started_at=utc_now())
        fenced = dict(source, schema_version=2, backend="DYNAMODB_MIGRATING", migration=migration)
        try:
            s3.put_object(Bucket=BUCKET, Key=key,
                Body=(json.dumps(fenced, ensure_ascii=False, separators=(",", ":")) + "\n").encode(),
                ContentType="application/json", ServerSideEncryption="AES256", IfMatch=etag)
            print("S3_PHASE2_BACKUP_AND_FENCE_READY", backup_key, flush=True)
            return source, migration
        except Exception as error:
            if error_code(error) not in ("PreconditionFailed", "ConditionalRequestConflict", "412", "409"):
                raise
    raise RuntimeError("Source changed repeatedly during migration; no data overwritten.")


def import_source(client, table, audit_table, source, migration):
    revision = len(source["audit_log"])
    meta = dict(record_id=META_KEY, project=PROJECT, schema_version=1, status="IMPORTING", revision=revision,
        deleted_count=len(source["deleted_jobs"]), audit_count=revision, audit_table=audit_table,
        migration_id=migration["id"], source_digest=migration["source_digest"], source_backup_key=migration["backup_key"],
        migration_started_at=migration["started_at"], projection_bucket=BUCKET, projection_prefix=PREFIX)
    existing = get_item(client, table, {"record_id": META_KEY})
    if existing:
        if existing.get("migration_id") != meta["migration_id"] or existing.get("source_digest") != meta["source_digest"]:
            raise RuntimeError("DynamoDB metadata belongs to another migration; refusing overwrite.")
        if existing["status"] == "READY":
            print("DYNAMODB_IMPORT_ALREADY_READY", flush=True)
            return
    else:
        put_once(client, table, meta)
    for job_id, record in source["deleted_jobs"].items():
        item = dict(record_id="JOB#" + job_id, version=revision, is_deleted=True, payload=record)
        put_once(client, table, item)
        if get_item(client, table, {"record_id": item["record_id"]}) != item:
            raise RuntimeError("Imported job verification failed.")
    for index, event in enumerate(source["audit_log"]):
        item = seed_audit(event, index, migration["source_digest"])
        put_once(client, audit_table, item)
        if get_item(client, audit_table, {"event_group": "AUDIT", "event_key": item["event_key"]}) != item:
            raise RuntimeError("Imported audit verification failed.")
    client.update_item(TableName=table, Key=encode_item({"record_id": META_KEY}),
        UpdateExpression="SET #status = :ready",
        ConditionExpression="#status = :importing AND migration_id = :migration",
        ExpressionAttributeNames={"#status": "status"},
        ExpressionAttributeValues=encode_item({":ready": "READY", ":importing": "IMPORTING", ":migration": migration["id"]}))
    print("DYNAMODB_IMPORT_VERIFIED", "deleted", len(source["deleted_jobs"]), "audit", len(source["audit_log"]), flush=True)


def verify_owned(glue, name, sql, table=False, legacy_file=None):
    try:
        existing = glue.get_table(DatabaseName=DATABASE, Name=name)["Table"]
    except Exception as error:
        if error_code(error) == "EntityNotFoundException":
            return
        raise
    parameters = existing.get("Parameters", {})
    if legacy_file and parameters.get("moderation_owner") == "vn-it-job-market-phase2":
        old = (ROOT / "sql" / legacy_file).read_text(encoding="utf-8-sig")
        verify_existing_table(glue, name, old, BUCKET, PREFIX)
        return
    if parameters.get("moderation_owner") != OWNER:
        raise RuntimeError(f"Existing object {name} has a different owner.")
    if table:
        descriptor = existing.get("StorageDescriptor", {})
        if (descriptor.get("Location", "").rstrip("/") != f"s3://{BUCKET}/{PREFIX}".rstrip("/")
                or descriptor.get("SerdeInfo", {}).get("SerializationLibrary") != "org.apache.hive.hcatalog.data.JsonSerDe"):
            raise RuntimeError("Existing v3 control table has different storage.")
    else:
        encoded = existing["ViewOriginalText"].removeprefix("/* Presto View: ").removesuffix(" */")
        rendered = json.loads(base64.b64decode(encoded))["originalSql"]
        if (parameters.get("moderation_sql_sha256") != sql_fingerprint(sql)
                or parameters.get("moderation_rendered_sha256") != sql_fingerprint(rendered)):
            raise RuntimeError(f"Existing view {name} changed; refusing overwrite.")


def provision_views(glue, athena):
    for name, filename in SQL_FILES:
        sql = (ROOT / "sql" / filename).read_text(encoding="utf-8-sig").replace("{{BUCKET}}", BUCKET).replace("{{PREFIX}}", PREFIX)
        verify_owned(glue, name, sql, table=name.endswith("control_v3"))
        execute_athena(athena, sql, BUCKET)
        if not name.endswith("control_v3"):
            mark_view_owned(glue, name, sql, OWNER)
        print("ATHENA_V3_READY", name, flush=True)


def activate_aliases(glue, athena):
    for name, filename, legacy in ALIASES:
        sql = (ROOT / "sql" / filename).read_text(encoding="utf-8-sig")
        verify_owned(glue, name, sql, legacy_file=legacy)
        execute_athena(athena, sql, BUCKET)
        mark_view_owned(glue, name, sql, OWNER)
        print("ATHENA_COMPAT_ALIAS_READY", name, flush=True)


def activate_config(table, audit_table):
    path = ROOT / ".streamlit" / "secrets.toml"
    text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    backup = path.with_name("secrets.toml.phase3.bak")
    if path.exists() and not backup.exists():
        with backup.open("x", encoding="utf-8") as output:
            output.write(text)
    section = (f'[moderation]\nbackend = "dynamodb"\ns3_bucket = "{BUCKET}"\ns3_prefix = "{PREFIX}"\n'
               f'dynamodb_table = "{table}"\naudit_table = "{audit_table}"\nregion = "ap-southeast-1"\n')
    pattern = r"(?ms)^\[moderation\][^\n]*\n.*?(?=^\[|\Z)"
    text = re.sub(pattern, lambda match: section + "\n", text) if re.search(pattern, text) else text.rstrip() + "\n\n" + section
    tomllib.loads(text)
    atomic_text(path, text)


def verify_runtime(store, athena):
    for _ in range(3):
        store.sync_projection()
        snapshot = store.snapshot()
        def count(sql):
            return int(execute_athena(athena, sql, BUCKET)[0]["n"])
        projection = execute_athena(athena, "SELECT revision FROM vn_it_job_market.itviec_moderation_control_v3 WHERE schema_version=2 AND backend='DYNAMODB'", BUCKET)
        deleted = count("SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_deleted_jobs")
        source = count("SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_current_jobs WHERE status='ACTIVE'")
        active = count("SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_active_jobs")
        leaks = count("SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_active_jobs j INNER JOIN vn_it_job_market.itviec_deleted_jobs d ON j.job_id=d.job_id")
        count("SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_active_job_skills")
        if store.metadata()["revision"] != snapshot["revision"]:
            continue
        if len(projection) != 1 or int(projection[0]["revision"]) != snapshot["revision"] or deleted != len(snapshot["deleted_jobs"]) or leaks:
            raise RuntimeError("DynamoDB/S3/Athena verification mismatch; not activating.")
        print("PHASE3_VERIFIED", json.dumps(dict(revision=snapshot["revision"], audit_count=snapshot["audit_count"], deleted=deleted,
              source_active=source, public_active=active, leaked=leaks)), flush=True)
        return
    raise RuntimeError("Moderation kept changing during verification; retry deployment.")


def deploy(table=STATE_TABLE, audit_table=AUDIT_TABLE):
    import boto3
    session = boto3.Session(region_name="ap-southeast-1")
    ddb, s3, glue, athena = (session.client(name) for name in ("dynamodb", "s3", "glue", "athena"))
    provision_table(ddb, table)
    provision_table(ddb, audit_table, audit=True)
    provision_views(glue, athena)
    for name, filename, legacy in ALIASES:
        verify_owned(glue, name, (ROOT / "sql" / filename).read_text(encoding="utf-8-sig"), legacy_file=legacy)
    source, migration = freeze_source(s3, ddb, table, audit_table)
    import_source(ddb, table, audit_table, source, migration)
    store = DynamoModerationStore(ddb, s3, table, audit_table)
    store.sync_projection()
    activate_aliases(glue, athena)
    verify_runtime(store, athena)
    marker = dict(table=table, audit_table=audit_table, migration_id=migration["id"], activated_at=utc_now())
    atomic_text(DEFAULT_PATH.with_name("moderation_dynamodb_active.json"), json.dumps(marker, indent=2))
    activate_config(table, audit_table)
    print("PHASE3_ACTIVATED: DynamoDB state + audit, S3/Athena projection; source and user data unchanged", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.parse_args()
    deploy()
````

## dashboard/verify_dynamo_transactions.py

````python
"""Exercise real DynamoDB transactions in owned temporary tables, never production job state."""
from pathlib import Path
import tempfile
import uuid

from deploy_moderation_phase3 import provision_table, PROJECT
from dynamo_codec import encode_item
from dynamo_moderation_store import DynamoModerationStore, META_KEY
from moderation_store import ModerationStore
from s3_store import BUCKET


if __name__ == "__main__":
    import boto3
    session = boto3.Session(region_name="ap-southeast-1")
    ddb, s3 = session.client("dynamodb"), session.client("s3")
    token = uuid.uuid4().hex
    table = "vn-it-job-market-modcheck-" + token
    audit = table + "-audit"
    prefix = f"control/moderation-v3-verification/{token}/"
    created = []
    with tempfile.TemporaryDirectory() as directory:
        try:
            for name, is_audit in ((table, False), (audit, True)):
                # Unique names; CreateTable must succeed before a table is registered for cleanup.
                schema = [{"AttributeName": "event_group" if is_audit else "record_id", "KeyType": "HASH"}]
                if is_audit:
                    schema.append({"AttributeName": "event_key", "KeyType": "RANGE"})
                ddb.create_table(TableName=name, KeySchema=schema,
                    AttributeDefinitions=[{"AttributeName": key["AttributeName"], "AttributeType": "S"} for key in schema],
                    BillingMode="PAY_PER_REQUEST", DeletionProtectionEnabled=False,
                    Tags=[{"Key": "Project", "Value": PROJECT}, {"Key": "Purpose", "Value": "verification"}])
                created.append(name)
                ddb.get_waiter("table_exists").wait(TableName=name, WaiterConfig={"Delay": 1, "MaxAttempts": 90})
            ddb.put_item(TableName=table, Item=encode_item(dict(record_id=META_KEY, project=PROJECT,
                schema_version=1, status="READY", revision=0, deleted_count=0, audit_count=0,
                migration_id=token, audit_table=audit, projection_bucket=BUCKET, projection_prefix=prefix)))
            store = DynamoModerationStore(ddb, s3, table, audit, BUCKET, prefix)
            store._local_gate = ModerationStore(Path(directory) / "verification_gate.json")
            record = dict(job_id="synthetic_phase3_job", title="Synthetic", company="Verification", location="HCM",
                status="DELETED", is_deleted=True, deleted_at="2026-10-27T10:00:00+07:00", deleted_by="verification",
                previous_status="ACTIVE", reason="Manual moderation", details="")
            event = dict(event_id=str(uuid.uuid4()), action="DELETE_JOB", job_id=record["job_id"], admin_user_id="verification",
                         timestamp="2026-10-27T10:00:00+07:00", old_status="ACTIVE", new_status="DELETED", reason="Manual moderation")
            store.commit_delete(record, event)
            assert store.is_deleted(record["job_id"])
            assert store.deleted_ids_for([record["job_id"], "not_deleted"]) == {record["job_id"]}
            store.sync_projection()
            first = store.list_audit(limit=1)
            assert first["records"][0]["event_id"] == event["event_id"]
            restore_event = dict(event, event_id=str(uuid.uuid4()), action="RESTORE_JOB", old_status="DELETED", new_status="ACTIVE")
            store.commit_restore(record["job_id"], dict(job_id=record["job_id"], status="ACTIVE", is_deleted=False,
                                                       deleted_at=None, deleted_by=None), restore_event)
            store.sync_projection()
            assert not store.is_deleted(record["job_id"])
            page = store.list_audit(limit=1)
            following = store.list_audit(limit=1, cursor=page["next_cursor"])
            assert [page["records"][0]["revision"], following["records"][0]["revision"]] == [2, 1]
            assert store.metadata()["audit_count"] == 2
            print("LIVE_DYNAMO_TRANSACTION_OK: delete, audit, strong batch read, restore, pagination and S3 projection")
        finally:
            # Cleanup only exact resources whose creation succeeded in this process.
            for name in reversed(created):
                info = ddb.describe_table(TableName=name)["Table"]
                tags = {tag["Key"]: tag["Value"] for tag in ddb.list_tags_of_resource(ResourceArn=info["TableArn"]).get("Tags", [])}
                if not name.startswith("vn-it-job-market-modcheck-") or tags.get("Purpose") != "verification" or tags.get("Project") != PROJECT:
                    raise RuntimeError("Unexpected temporary table owner; refusing cleanup.")
                ddb.delete_table(TableName=name)
            s3.delete_object(Bucket=BUCKET, Key=prefix + "job_moderation.json")
            print("OWNED_VERIFICATION_RESOURCES_CLEANED")
````

## tests/fake_dynamo.py

````python
"""Small low-level DynamoDB test double with atomic transactions and paginated reads."""
import copy
from dynamo_codec import encode_item, decode_item


class DynamoError(Exception):
    def __init__(self, code):
        self.response = {"Error": {"Code": code}}


class FakeDynamo:
    def __init__(self):
        self.tables = {"state": {}, "audit": {}}
        self.before_tx = None
        self.before_batch = None
        self.lose_response = False
        self.fail = False
        self.fail_transaction = False
        self.unprocessed_once = False
        self.unprocessed_always = False
        self.batch_sizes = []
        self.scans = 0

    def _key(self, item):
        return (item["record_id"],) if "record_id" in item else (item["event_group"], item["event_key"])

    def get_item(self, TableName, Key, ConsistentRead):
        assert ConsistentRead is True
        if self.fail:
            raise DynamoError("AccessDeniedException")
        item = self.tables[TableName].get(self._key(decode_item(Key)))
        return {"Item": copy.deepcopy(item)} if item else {}

    def put_item(self, TableName, Item, **kwargs):
        key = self._key(decode_item(Item))
        if kwargs.get("ConditionExpression") and key in self.tables[TableName]:
            raise DynamoError("ConditionalCheckFailedException")
        self.tables[TableName][key] = copy.deepcopy(Item)
        return {}

    def update_item(self, TableName, Key, **kwargs):
        key = self._key(decode_item(Key))
        item = decode_item(self.tables[TableName][key])
        values = decode_item(kwargs["ExpressionAttributeValues"])
        if item["status"] != values[":importing"] or item["migration_id"] != values[":migration"]:
            raise DynamoError("ConditionalCheckFailedException")
        item["status"] = values[":ready"]
        self.tables[TableName][key] = encode_item(item)
        return {}

    def scan(self, TableName, **kwargs):
        assert kwargs["ConsistentRead"] is True
        self.scans += 1
        rows = [item for item in self.tables[TableName].values()
                if decode_item(item).get("record_id", "").startswith("JOB#") and decode_item(item).get("is_deleted")]
        rows.sort(key=lambda item: decode_item(item)["record_id"])
        cursor = kwargs.get("ExclusiveStartKey")
        if cursor:
            key = decode_item(cursor)["record_id"]
            rows = [item for item in rows if decode_item(item)["record_id"] > key]
        page = rows[:2]
        result = {"Items": copy.deepcopy(page)}
        if len(rows) > len(page):
            result["LastEvaluatedKey"] = encode_item({"record_id": decode_item(page[-1])["record_id"]})
        return result

    def batch_get_item(self, RequestItems):
        if self.before_batch:
            callback, self.before_batch = self.before_batch, None
            callback()
        result = {}
        for table, request in RequestItems.items():
            assert request["ConsistentRead"] is True
            self.batch_sizes.append(len(request["Keys"]))
            assert len(request["Keys"]) <= 100
            if self.unprocessed_once or self.unprocessed_always:
                self.unprocessed_once = False
                return {"Responses": {}, "UnprocessedKeys": RequestItems}
            result[table] = [copy.deepcopy(self.tables[table][self._key(decode_item(key))])
                             for key in request["Keys"] if self._key(decode_item(key)) in self.tables[table]]
        return {"Responses": result, "UnprocessedKeys": {}}

    def query(self, TableName, **kwargs):
        assert kwargs["ConsistentRead"] is True
        rows = [item for item in self.tables[TableName].values() if decode_item(item)["event_group"] == "AUDIT"]
        rows.sort(key=lambda item: decode_item(item)["event_key"], reverse=not kwargs["ScanIndexForward"])
        cursor = kwargs.get("ExclusiveStartKey")
        if cursor:
            key = decode_item(cursor)["event_key"]
            rows = [item for item in rows if decode_item(item)["event_key"] < key]
        page = rows[:kwargs["Limit"]]
        result = {"Items": copy.deepcopy(page)}
        if len(rows) > len(page):
            row = decode_item(page[-1])
            result["LastEvaluatedKey"] = encode_item({"event_group": "AUDIT", "event_key": row["event_key"]})
        return result

    def transact_write_items(self, TransactItems, ClientRequestToken):
        assert len(ClientRequestToken) <= 36
        if self.before_tx:
            callback, self.before_tx = self.before_tx, None
            callback()
        if self.fail_transaction:
            raise DynamoError("AccessDeniedException")
        pending = copy.deepcopy(self.tables)
        for action in TransactItems:
            if "Update" in action:
                update = action["Update"]
                key = self._key(decode_item(update["Key"]))
                old = decode_item(pending[update["TableName"]][key])
                values = decode_item(update["ExpressionAttributeValues"])
                if old["status"] != "READY" or old["revision"] != values[":old"]:
                    raise DynamoError("TransactionCanceledException")
                old.update(revision=values[":new"], deleted_count=values[":dc"], audit_count=values[":ac"], updated_at=values[":ts"])
                pending[update["TableName"]][key] = encode_item(old)
            else:
                put = action["Put"]
                value = decode_item(put["Item"])
                key = self._key(value)
                existing = pending[put["TableName"]].get(key)
                if "attribute_not_exists" in put["ConditionExpression"]:
                    if existing:
                        raise DynamoError("TransactionCanceledException")
                else:
                    expected = decode_item(put["ExpressionAttributeValues"])[":old"]
                    if not existing or decode_item(existing)["version"] != expected:
                        raise DynamoError("TransactionCanceledException")
                pending[put["TableName"]][key] = copy.deepcopy(put["Item"])
        self.tables = pending
        if self.lose_response:
            self.lose_response = False
            raise DynamoError("InternalServerError")
        return {}
````

## tests/test_dynamo_moderation.py

````python
"""DynamoDB transactions, audit pagination, authoritative filtering and projection safety."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
import uuid
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from dynamo_codec import encode_item, decode_item
from dynamo_moderation_store import DynamoModerationStore, META_KEY
from moderation_store import ModerationStore, ModerationError, filter_public_jobs
from fake_dynamo import FakeDynamo
from test_s3_moderation import FakeS3WithHead
from test_s3_store import S3Error


class ProjectionS3(FakeS3WithHead):
    def __init__(self):
        super().__init__()
        self.metadata = {}
        self.fail_put = False

    def put_object(self, **kwargs):
        if self.fail_put:
            raise S3Error("AccessDenied")
        super().put_object(**kwargs)
        self.metadata[kwargs["Key"]] = kwargs.get("Metadata", {})
        return {"ETag": self.objects[kwargs["Key"]][1]}

    def head_object(self, **kwargs):
        result = super().head_object(**kwargs)
        result["Metadata"] = self.metadata.get(kwargs["Key"], {})
        return result


class DynamoModerationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.ddb, self.s3 = FakeDynamo(), ProjectionS3()
        self.first = DynamoModerationStore(self.ddb, self.s3, "state", "audit", "test-bucket")
        self.second = DynamoModerationStore(self.ddb, self.s3, "state", "audit", "test-bucket")
        self.first._local_gate = ModerationStore(Path(self.temp.name) / "host1.json")
        self.second._local_gate = ModerationStore(Path(self.temp.name) / "host2.json")
        self.ddb.put_item(TableName="state", Item=encode_item(dict(record_id=META_KEY, project="vn-it-job-market",
            schema_version=1, status="READY", revision=0, deleted_count=0, audit_count=0, migration_id="migration-1",
            audit_table="audit", projection_bucket="test-bucket", projection_prefix="control/moderation/")))
        self.first.sync_projection()

    def tearDown(self):
        self.temp.cleanup()

    def record(self, job_id="itviec_one"):
        return dict(job_id=job_id, title="Engineer", company="ABC", location="HCM", status="DELETED", is_deleted=True,
                    deleted_at="2026-10-27T10:00:00+07:00", deleted_by="admin", previous_status="ACTIVE", reason="Spam", details="")

    def event(self, job_id="itviec_one", action="DELETE_JOB"):
        return dict(event_id=str(uuid.uuid4()), action=action, job_id=job_id, timestamp="2026-10-27T10:00:00+07:00",
                    admin_user_id="admin", old_status="ACTIVE", new_status="DELETED", reason="Spam", title="Engineer", company="ABC")

    def test_transaction_writes_state_and_audit_or_neither(self):
        before = copy.deepcopy(self.ddb.tables)
        self.ddb.fail_transaction = True
        with self.assertRaises(ModerationError):
            self.first.commit_delete(self.record(), self.event())
        self.assertEqual(self.ddb.tables, before)
        self.ddb.fail_transaction = False
        self.first.commit_delete(self.record(), self.event())
        self.assertTrue(self.second.is_deleted("itviec_one"))
        self.assertEqual(self.first.metadata()["audit_count"], 1)
        self.assertEqual(len(self.ddb.tables["audit"]), 1)
        self.assertEqual(self.second.list_audit()["records"][0]["admin_user_id"], "admin")

    def test_conflict_retry_retains_both_job_changes_and_events(self):
        self.ddb.before_tx = lambda: self.second.commit_delete(self.record("itviec_two"), self.event("itviec_two"))
        self.first.commit_delete(self.record(), self.event())
        self.assertEqual(self.first.deleted_ids(), {"itviec_one", "itviec_two"})
        self.assertEqual(self.first.metadata()["revision"], 2)
        self.assertEqual(len(self.ddb.tables["audit"]), 2)

    def test_lost_success_response_does_not_duplicate_event(self):
        self.ddb.lose_response = True
        self.first.commit_delete(self.record(), self.event())
        self.assertEqual(self.first.metadata()["revision"], 1)
        self.assertEqual(len(self.ddb.tables["audit"]), 1)
        with self.assertRaises(ValueError):
            self.first.commit_delete(self.record(), self.event())
        self.assertEqual(len(self.ddb.tables["audit"]), 1)

    def test_restore_keeps_audit_and_paginates_in_commit_order(self):
        for index in range(6):
            job_id = f"itviec_{index}"
            self.first.commit_delete(self.record(job_id), self.event(job_id))
        self.first.commit_restore("itviec_0", dict(job_id="itviec_0", status="ACTIVE", is_deleted=False, deleted_at=None, deleted_by=None), self.event("itviec_0", "RESTORE_JOB"))
        self.assertFalse(self.first.is_deleted("itviec_0"))
        first = self.first.list_audit(limit=3)
        second = self.first.list_audit(limit=3, cursor=first["next_cursor"])
        third = self.first.list_audit(limit=3, cursor=second["next_cursor"])
        rows = first["records"] + second["records"] + third["records"]
        self.assertEqual([row["revision"] for row in rows], list(range(7, 0, -1)))
        self.assertEqual(len({row["event_id"] for row in rows}), 7)
        self.assertIsNone(third["next_cursor"])

    def test_public_batch_checks_are_strong_and_do_not_scan_audit(self):
        import pandas as pd
        self.first.commit_delete(self.record(), self.event())
        self.ddb.unprocessed_once = True
        ids = ["itviec_one"] + [f"active_{index}" for index in range(204)]
        scans_before = self.ddb.scans
        jobs = pd.DataFrame([dict(job_id=job_id, status="ACTIVE") for job_id in ids])
        visible = filter_public_jobs(jobs, self.first)
        self.assertEqual(len(visible), 204)
        self.assertNotIn("itviec_one", visible["job_id"].tolist())
        self.assertEqual(self.ddb.scans, scans_before)
        self.assertTrue(all(size <= 100 for size in self.ddb.batch_sizes))
        self.ddb.unprocessed_always = True
        with self.assertRaises(ModerationError):
            self.first.deleted_ids_for(["itviec_one"])

    def test_missing_or_inconsistent_metadata_fails_closed(self):
        self.ddb.tables["state"].pop((META_KEY,))
        with self.assertRaises(ModerationError):
            self.first.deleted_ids_for(["itviec_one"])

    def test_zero_deleted_count_avoids_empty_key_batch_reads(self):
        self.assertEqual(self.first.deleted_ids_for([f"job_{index}" for index in range(822)]), set())
        self.assertEqual(self.ddb.batch_sizes, [])

    def test_batch_retries_if_moderation_changes_between_reads(self):
        self.first.commit_delete(self.record(), self.event())
        self.ddb.before_batch = lambda: self.second.commit_delete(self.record("itviec_two"), self.event("itviec_two"))
        self.assertEqual(self.first.deleted_ids_for(["itviec_one", "itviec_two"]), {"itviec_one", "itviec_two"})

    def test_old_projection_never_overwrites_a_newer_host_snapshot(self):
        self.first.commit_delete(self.record(), self.event())
        def other_publisher():
            self.second.commit_delete(self.record("itviec_two"), self.event("itviec_two"))
            self.second.sync_projection()
        self.s3.before_put = other_publisher
        self.first.sync_projection()
        projection = json.loads(self.s3.objects["control/moderation/job_moderation.json"][0])
        self.assertEqual(projection["revision"], 2)
        self.assertEqual(set(projection["deleted_jobs"]), {"itviec_one", "itviec_two"})
        self.assertEqual(projection["schema_version"], 2)
        self.assertEqual(projection["audit_log"], [])

    def test_projection_failure_preserves_transaction_and_retries_without_audit_duplicate(self):
        from job_admin_service import JobAdminService
        service = JobAdminService(self.first, lookup=lambda job_id: dict(job_id=job_id, title="Engineer", company="ABC", location="HCM", status="ACTIVE"))
        self.s3.fail_put = True
        with patch("job_admin_service._current_admin", return_value=dict(user_id="admin", role="ADMIN")):
            result = service.delete_job("itviec_one", "Spam")
        self.assertTrue(result["_projection_pending"])
        self.assertTrue(self.first.is_deleted("itviec_one"))
        self.assertEqual(len(self.ddb.tables["audit"]), 1)
        self.s3.fail_put = False
        self.first.signature()
        self.assertEqual(len(self.ddb.tables["audit"]), 1)
        projection = json.loads(self.s3.objects["control/moderation/job_moderation.json"][0])
        self.assertIn("itviec_one", projection["deleted_jobs"])
````

## tests/test_dynamo_migration.py

````python
"""Migration preserves complete legacy audit, fences old writers and resumes safely."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from fake_dynamo import FakeDynamo
from test_dynamo_moderation import ProjectionS3
from dynamo_moderation_store import DynamoModerationStore
from moderation_store import ModerationStore, ModerationError
from s3_moderation_store import S3ModerationStore
import deploy_moderation_phase3 as deployment


class DynamoMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.ddb, self.s3 = FakeDynamo(), ProjectionS3()
        self.key = "control/moderation/job_moderation.json"
        self.source = dict(schema_version=1, deleted_jobs={"itviec_one": dict(job_id="itviec_one", title="Engineer",
            company="ABC", location="HCM", status="DELETED", is_deleted=True, reason="Spam", details="legacy",
            deleted_at="2026-10-27T10:00:00+07:00", deleted_by="old-admin", previous_status="ACTIVE")},
            audit_log=[dict(action="DELETE_JOB", job_id="itviec_one", admin_user_id="old-admin", timestamp="2026-10-27T10:00:00+07:00")])
        self.raw = (json.dumps(self.source) + "\n").encode()
        self.s3.put_object(Bucket=deployment.BUCKET, Key=self.key, Body=self.raw, ServerSideEncryption="AES256")

    def tearDown(self):
        self.temp.cleanup()

    def test_backup_fence_import_and_resume_preserve_audit_and_state(self):
        source, migration = deployment.freeze_source(self.s3, self.ddb, "state", "audit")
        self.assertEqual(source, self.source)
        self.assertEqual(self.s3.objects[migration["backup_key"]][0], self.raw)
        legacy = S3ModerationStore(self.s3, deployment.BUCKET)
        legacy._local_gate = ModerationStore(Path(self.temp.name) / "old_gate.json")
        with self.assertRaises(ModerationError):
            legacy.update(lambda data: data["deleted_jobs"].clear())
        deployment.import_source(self.ddb, "state", "audit", source, migration)
        store = DynamoModerationStore(self.ddb, self.s3, "state", "audit", deployment.BUCKET)
        store._local_gate = ModerationStore(Path(self.temp.name) / "new_gate.json")
        self.assertTrue(store.is_deleted("itviec_one"))
        audit = store.list_audit()["records"][0]
        for key, value in self.source["audit_log"][0].items():
            self.assertEqual(audit[key], value)
        store.commit_restore("itviec_one", dict(job_id="itviec_one", status="ACTIVE", is_deleted=False, deleted_at=None, deleted_by=None),
            dict(event_id="new-restore", action="RESTORE_JOB", job_id="itviec_one", timestamp="2026-10-27T11:00:00+07:00", admin_user_id="new-admin"))
        store.sync_projection()
        before = copy.deepcopy(self.ddb.tables)
        resumed_source, resumed = deployment.freeze_source(self.s3, self.ddb, "state", "audit")
        deployment.import_source(self.ddb, "state", "audit", resumed_source, resumed)
        self.assertEqual(self.ddb.tables, before)
        self.assertFalse(store.is_deleted("itviec_one"))
        self.assertEqual(store.metadata()["audit_count"], 2)
        self.assertEqual(self.s3.objects[migration["backup_key"]][0], self.raw)

    def test_source_changed_before_freeze_is_not_lost(self):
        updated = copy.deepcopy(self.source)
        updated["audit_log"].append(dict(action="LEGACY_EVENT", timestamp="2026-10-27T10:01:00+07:00"))
        def legacy_write():
            self.s3.put_object(Bucket=deployment.BUCKET, Key=self.key, Body=json.dumps(updated).encode(),
                ServerSideEncryption="AES256", IfMatch=self.s3.objects[self.key][1])
        self.s3.before_put = legacy_write
        source, migration = deployment.freeze_source(self.s3, self.ddb, "state", "audit")
        self.assertEqual(source, updated)
        self.assertEqual(json.loads(self.s3.objects[migration["backup_key"]][0]), updated)

    def test_existing_target_from_another_migration_is_not_overwritten(self):
        source, migration = deployment.freeze_source(self.s3, self.ddb, "state", "audit")
        deployment.import_source(self.ddb, "state", "audit", source, migration)
        before = copy.deepcopy(self.ddb.tables)
        bad = dict(migration, id="another-migration")
        with self.assertRaises(RuntimeError):
            deployment.import_source(self.ddb, "state", "audit", source, bad)
        self.assertEqual(self.ddb.tables, before)

    def test_configuration_preserves_auth_and_creates_phase2_backup(self):
        import tomllib
        root = Path(self.temp.name)
        secrets = root / ".streamlit" / "secrets.toml"
        secrets.parent.mkdir()
        original = '[auth]\nbackend="s3"\nallow_registration=true\n[moderation]\nbackend="s3"\n'
        secrets.write_text(original)
        with patch.object(deployment, "ROOT", root):
            deployment.activate_config("state", "audit")
        config = tomllib.loads(secrets.read_text())
        self.assertEqual(config["auth"]["backend"], "s3")
        self.assertTrue(config["auth"]["allow_registration"])
        self.assertEqual(config["moderation"]["backend"], "dynamodb")
        self.assertEqual(secrets.with_name("secrets.toml.phase3.bak").read_text(), original)

    def test_provisioning_retries_new_table_backup_initialization(self):
        from unittest.mock import Mock
        from fake_dynamo import DynamoError
        client = Mock()
        client.describe_table.return_value = {"Table": {"TableArn": "test-arn", "TableStatus": "ACTIVE",
            "DeletionProtectionEnabled": True, "KeySchema": [{"AttributeName": "record_id", "KeyType": "HASH"}]}}
        client.list_tags_of_resource.return_value = {"Tags": [{"Key": "Project", "Value": deployment.PROJECT},
            {"Key": "Purpose", "Value": "moderation-state"}]}
        client.update_continuous_backups.side_effect = [DynamoError("ContinuousBackupsUnavailableException"), {}]
        client.describe_continuous_backups.return_value = {"ContinuousBackupsDescription": {
            "PointInTimeRecoveryDescription": {"PointInTimeRecoveryStatus": "ENABLED"}}}
        with patch.object(deployment.time, "sleep", return_value=None):
            deployment.provision_table(client, "state")
        self.assertEqual(client.update_continuous_backups.call_count, 2)
````

## sql/create_itviec_moderation_v3_table.sql

````sql
CREATE EXTERNAL TABLE IF NOT EXISTS vn_it_job_market.itviec_moderation_control_v3 (
    schema_version INT,
    backend STRING,
    revision BIGINT,
    deleted_jobs MAP<STRING, STRUCT<
        job_id:STRING,
        title:STRING,
        company:STRING,
        location:STRING,
        status:STRING,
        is_deleted:BOOLEAN,
        previous_status:STRING,
        deleted_at:STRING,
        deleted_by:STRING,
        reason:STRING,
        details:STRING
    >>
)
ROW FORMAT SERDE 'org.apache.hive.hcatalog.data.JsonSerDe'
STORED AS TEXTFILE
LOCATION 's3://{{BUCKET}}/{{PREFIX}}'
TBLPROPERTIES ('classification'='json', 'moderation_owner'='vn-it-job-market-phase3');
````

## sql/create_itviec_deleted_jobs_v3_view.sql

````sql
CREATE OR REPLACE VIEW vn_it_job_market.itviec_deleted_jobs_v3 AS
SELECT
    job_key AS job_id,
    entry.title,
    entry.company,
    entry.location,
    entry.status,
    entry.is_deleted,
    entry.previous_status,
    entry.deleted_at,
    entry.deleted_by,
    entry.reason,
    entry.details
FROM vn_it_job_market.itviec_moderation_control_v3
CROSS JOIN UNNEST(deleted_jobs) AS t(job_key, entry)
WHERE schema_version = 2
    AND backend = 'DYNAMODB'
    AND entry.is_deleted = true
    AND entry.status = 'DELETED';
````

## sql/create_itviec_active_jobs_v3_view.sql

````sql
CREATE OR REPLACE VIEW vn_it_job_market.itviec_active_jobs_v3 AS
SELECT j.*
FROM vn_it_job_market.itviec_current_jobs j
WHERE j.status = 'ACTIVE'
    AND (
        SELECT COUNT(*)
        FROM vn_it_job_market.itviec_moderation_control_v3
        WHERE schema_version = 2 AND backend = 'DYNAMODB' AND deleted_jobs IS NOT NULL
    ) = 1
    AND NOT EXISTS (
        SELECT 1
        FROM vn_it_job_market.itviec_deleted_jobs_v3 d
        WHERE d.job_id = j.job_id
    );
````

## sql/create_itviec_active_skills_v3_view.sql

````sql
CREATE OR REPLACE VIEW vn_it_job_market.itviec_active_job_skills_v3 AS
SELECT job_id, title, company, location, level, experience, posted_date, status, skill
FROM vn_it_job_market.itviec_active_jobs_v3
CROSS JOIN UNNEST(skills) AS t(skill);
````

## sql/alias_itviec_deleted_jobs_v3.sql

````sql
CREATE OR REPLACE VIEW vn_it_job_market.itviec_deleted_jobs AS
SELECT * FROM vn_it_job_market.itviec_deleted_jobs_v3;
````

## sql/alias_itviec_active_jobs_v3.sql

````sql
CREATE OR REPLACE VIEW vn_it_job_market.itviec_active_jobs AS
SELECT * FROM vn_it_job_market.itviec_active_jobs_v3;
````

## sql/alias_itviec_active_job_skills_v3.sql

````sql
CREATE OR REPLACE VIEW vn_it_job_market.itviec_active_job_skills AS
SELECT * FROM vn_it_job_market.itviec_active_job_skills_v3;
````

## config/moderation_dynamodb_iam_policy.json

````json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ReadModerationState",
      "Effect": "Allow",
      "Action": ["dynamodb:GetItem", "dynamodb:BatchGetItem", "dynamodb:Scan"],
      "Resource": "arn:aws:dynamodb:ap-southeast-1:381924757765:table/vn-it-job-market-moderation"
    },
    {
      "Sid": "ReadAuditPages",
      "Effect": "Allow",
      "Action": ["dynamodb:GetItem", "dynamodb:Query"],
      "Resource": "arn:aws:dynamodb:ap-southeast-1:381924757765:table/vn-it-job-market-moderation-audit"
    },
    {
      "Sid": "TransactionalStateWritesOnly",
      "Effect": "Allow",
      "Action": ["dynamodb:PutItem", "dynamodb:UpdateItem"],
      "Resource": "arn:aws:dynamodb:ap-southeast-1:381924757765:table/vn-it-job-market-moderation",
      "Condition": {"ForAnyValue:StringEquals": {"dynamodb:EnclosingOperation": ["TransactWriteItems"]}}
    },
    {
      "Sid": "TransactionalAuditAppendOnly",
      "Effect": "Allow",
      "Action": "dynamodb:PutItem",
      "Resource": "arn:aws:dynamodb:ap-southeast-1:381924757765:table/vn-it-job-market-moderation-audit",
      "Condition": {"ForAnyValue:StringEquals": {"dynamodb:EnclosingOperation": ["TransactWriteItems"]}}
    },
    {
      "Sid": "ReadWriteAthenaProjection",
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject"],
      "Resource": "arn:aws:s3:::vn-it-job-market-data-381924757765-ap-southeast-1-an/control/moderation/job_moderation.json"
    },
    {
      "Sid": "ReadPhase3ViewMetadata",
      "Effect": "Allow",
      "Action": ["glue:GetDatabase", "glue:GetTable", "glue:GetPartitions"],
      "Resource": [
        "arn:aws:glue:ap-southeast-1:381924757765:catalog",
        "arn:aws:glue:ap-southeast-1:381924757765:database/vn_it_job_market",
        "arn:aws:glue:ap-southeast-1:381924757765:table/vn_it_job_market/itviec_moderation_control_v3",
        "arn:aws:glue:ap-southeast-1:381924757765:table/vn_it_job_market/itviec_deleted_jobs_v3",
        "arn:aws:glue:ap-southeast-1:381924757765:table/vn_it_job_market/itviec_active_jobs_v3",
        "arn:aws:glue:ap-southeast-1:381924757765:table/vn_it_job_market/itviec_active_job_skills_v3"
      ]
    }
  ]
}
````
