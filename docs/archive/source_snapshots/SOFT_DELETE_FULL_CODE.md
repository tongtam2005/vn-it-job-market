# Full code — Soft delete Phase 1

Full source of every added/modified code/config file for this change.

## .gitignore

````text
.streamlit/secrets.toml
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
def load_jobs():
    df = run_athena_query(
        """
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
        FROM vn_it_job_market.itviec_current_jobs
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
def load_skills():
    df = run_athena_query(
        """
        SELECT
            job_id,
            skill
        FROM vn_it_job_market.itviec_job_skills
        """
    )
    if df.empty:
        return pd.DataFrame(columns=["job_id", "skill"])
    return df.dropna(subset=["skill"]).drop_duplicates(subset=["job_id", "skill"])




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
from moderation_store import ModerationStore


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
        # Serialize the check + personal write with moderation so stale UI cannot bypass deletion.
        with ModerationStore().guard() as control:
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
from moderation_store import ModerationStore, ModerationError, is_job_deleted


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
_THREAD_LOCK = threading.RLock()


class ModerationError(RuntimeError):
    pass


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
        if (not isinstance(data, dict) or data.get("schema_version") != 1
                or not isinstance(data.get("deleted_jobs"), dict)
                or not isinstance(data.get("audit_log"), list)):
            raise ModerationError("File control không đúng cấu trúc; cần khôi phục từ bản sao lưu.")
        for job_id, record in data["deleted_jobs"].items():
            if (not isinstance(record, dict) or record.get("job_id") != job_id
                    or record.get("is_deleted") is not True or record.get("status") != "DELETED"):
                raise ModerationError("Bản ghi job đã xóa không hợp lệ.")
        if any(not isinstance(event, dict) for event in data["audit_log"]):
            raise ModerationError("Audit log không hợp lệ.")
        return data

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


def is_job_deleted(job_id):
    return job_id in ModerationStore().deleted_ids()


def filter_public_jobs(jobs, store=None):
    """Read control on every rerun, independently of Athena's cached job data."""
    deleted = (store or ModerationStore()).deleted_ids()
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

from moderation_store import ModerationStore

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

    def delete_job(self, job_id, reason, details=""):
        admin = _current_admin()
        if not isinstance(job_id, str) or not job_id.strip():
            raise ValueError("Job ID không hợp lệ.")
        if reason not in REASONS or not isinstance(details, str) or len(details) > 500:
            raise ValueError("Vui lòng chọn lý do xóa hợp lệ (ghi chú tối đa 500 ký tự).")
        if reason == "Other" and not details.strip():
            raise ValueError("Vui lòng ghi rõ lý do Other.")
        if job_id in self.store.deleted_ids():
            raise ValueError("Job đã bị xóa trước đó.")
        job = self.lookup(job_id)
        if job is None:
            raise ValueError("Không tìm thấy job trong dữ liệu hiện tại; chưa xóa.")
        # Permissions can change while the Athena lookup is running.
        admin = _current_admin()
        stamp = datetime.now(timezone(timedelta(hours=7))).isoformat(timespec="seconds")
        snapshot = {key: str(job.get(key) or "") for key in ("job_id", "title", "company", "location")}
        def change(data):
            if job_id in data["deleted_jobs"]:
                raise ValueError("Job đã bị xóa bởi một phiên khác.")
            record = dict(snapshot, job_id=job_id, status="DELETED", is_deleted=True,
                          previous_status=job.get("status", "ACTIVE"), deleted_at=stamp,
                          deleted_by=admin["user_id"], reason=reason, details=details.strip())
            data["deleted_jobs"][job_id] = record
            data["audit_log"].append(dict(event_id=str(uuid.uuid4()), action="DELETE_JOB",
                job_id=job_id, admin_user_id=admin["user_id"], timestamp=stamp,
                old_status=record["previous_status"], new_status="DELETED", reason=reason,
                details=details.strip(), title=record["title"], company=record["company"]))
            return record
        return self.store.update(change)

    def restore_job(self, job_id):
        admin = _current_admin()
        if job_id not in self.store.deleted_ids():
            raise ValueError("Job không nằm trong danh sách đã xóa.")
        job = self.lookup(job_id)
        status = job.get("status", "UNKNOWN") if job else "NOT_IN_CURRENT"
        admin = _current_admin()
        stamp = datetime.now(timezone(timedelta(hours=7))).isoformat(timespec="seconds")
        def change(data):
            record = data["deleted_jobs"].pop(job_id, None)
            if record is None:
                raise ValueError("Job đã được khôi phục bởi một phiên khác.")
            data["audit_log"].append(dict(event_id=str(uuid.uuid4()), action="RESTORE_JOB",
                job_id=job_id, admin_user_id=admin["user_id"], timestamp=stamp,
                old_status="DELETED", new_status=status, reason=record["reason"],
                details=record.get("details", ""), title=record["title"], company=record["company"]))
            return dict(job_id=job_id, status=status, is_deleted=False, deleted_at=None, deleted_by=None)
        return self.store.update(change)

    def get_deleted_jobs(self):
        _current_admin()
        return list(self.store.read()["deleted_jobs"].values())

    def get_audit_log(self):
        _current_admin()
        return self.store.read()["audit_log"]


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
from moderation_store import ModerationError, ModerationStore


def refresh_after_change(message):
    load_job_catalog.clear()
    load_jobs.clear()
    load_skills.clear()
    st.session_state._moderation_notice = message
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
            JobAdminService().delete_job(job["job_id"], reason, details)
        except (ValueError, PermissionError, ModerationError, RuntimeError) as error:
            st.error(str(error))
        else:
            clear_delete_confirmation()
            refresh_after_change("Đã xóa mềm job và ghi audit log.")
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
            events = JobAdminService().get_audit_log()
            st.dataframe(pd.DataFrame(list(reversed(events))), hide_index=True, use_container_width=True)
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
"""Detect moderation changes in open sessions without requerying Athena each tick."""
import streamlit as st
from moderation_store import DEFAULT_PATH


@st.fragment(run_every=10)
def watch_moderation():
    try:
        info = DEFAULT_PATH.stat()
        signature = (info.st_mtime_ns, info.st_size)
    except FileNotFoundError:
        signature = None
    except OSError:
        signature = "unreadable"
    previous = st.session_state.get("_moderation_signature", signature)
    st.session_state._moderation_signature = signature
    if previous != signature:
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
from job_data import load_jobs
from moderation_store import ModerationStore, ModerationError

ROOT = Path(__file__).resolve().parents[1]


def data_quality():
    require_role("ADMIN")
    st.title("Data Quality")
    st.caption("Kiểm tra tin ACTIVE trong Athena; số liệu nguồn gồm cả tin đang bị moderation ẩn.")
    try:
        jobs = load_jobs()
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
                              self.service.get_deleted_jobs, self.service.get_audit_log):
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
"""Export full changed source files for review without including credentials or runtime data."""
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
]

if __name__ == "__main__":
    target = ROOT / "docs" / "SOFT_DELETE_FULL_CODE.md"
    sections = ["# Full code — Soft delete Phase 1\n\nFull source of every added/modified code/config file for this change.\n"]
    for name in FILES:
        path = ROOT / name
        language = "python" if path.suffix == ".py" else "text"
        sections.append(f"\n## {name}\n\n````{language}\n{path.read_text(encoding='utf-8-sig').rstrip()}\n````\n")
    target.write_text("".join(sections), encoding="utf-8")
    archive = ROOT / "docs" / "soft_delete_phase1_source.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for name in FILES + ["docs/SOFT_DELETE.md", "AUTHENTICATION.md"]:
            bundle.write(ROOT / name, arcname=name)
    print("Exported", len(FILES), "source/config files; credentials and runtime control data excluded.")
````
