"""Optional session login and server-side role checks for Streamlit."""
import time
import math
from textwrap import dedent
from collections.abc import Mapping

import streamlit as st

from passwords import hash_password, verify_password
from s3_store import StorageError
from ui_labels import ROLE_LABELS, message_vi
from render_context import fresh_operation, invalidate_read, profiled

# Unknown usernames still pay the password hashing cost.
DUMMY_HASH = hash_password("dummy-account-password")


def init_session():
    defaults = dict(logged_in=False, user_id=None, username=None, email=None,
                    role="GUEST", pending_action=None, selected_job_id=None,
                    _auth_username=None, _login_failures=0, _login_retry_at=0.0)
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


@profiled("auth.accounts")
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


@profiled("auth.current_user")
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
    if st.session_state.get("_auth_version", 0) != account.get("session_version", 0):
        logout()
        return None
    st.session_state._auth_unavailable = False
    user = dict(user_id=account["user_id"], username=username,
                email=account.get("email", ""), role=account["role"])
    st.session_state.update(user)
    return user


@profiled("auth.login")
@fresh_operation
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
        if valid_account(account):
            from user_storage import auth_config, user_store
            config = auth_config()
            if config.get("backend", "secrets" if "users" in config else "s3") == "s3":
                from account_security import reserve_login_attempt
                if not reserve_login_attempt(user_store(), username):
                    st.session_state._login_error = "throttled"
                    st.session_state._login_retry_at = time.monotonic() + 300
                    return False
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
    st.session_state.update(logged_in=True, _auth_username=username, _auth_version=account.get("session_version", 0),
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
    invalidate_read()
    for key in ("logged_in", "user_id", "username", "email", "role", "_auth_username", "_auth_version", "auth_mode", "_auth_open"):
        st.session_state.pop(key, None)
    # Personal state must not carry over to another account in the same session.
    st.session_state.pending_action = None
    st.session_state.selected_job_id = None
    st.session_state.pop('_job_action_notice', None)
    st.session_state.pop("_admin_delete_pending", None)
    st.session_state.pop("_admin_restore_pending", None)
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


def _open_auth(mode):
    st.session_state.update(_auth_open=True, _auth_panel_closed=False, auth_mode=mode)


def _close_auth():
    st.session_state.update(_auth_open=False, _auth_panel_closed=True, auth_mode="login")
    st.session_state.pop("auth_login_password", None)


@st.dialog("Tài khoản Vietnam IT Job Market", width="small", dismissible=False)
def account_dialog():
    mode = st.session_state.get("auth_mode", "login")
    st.markdown(dedent("""\
    <style>
    div[data-testid="stDialog"] div[role="dialog"] {border-radius:20px; border:1px solid #cbdcf5;}
    div[data-testid="stDialog"] div[data-testid="stForm"] {border:0; padding:0;}
    div[data-testid="stDialog"] button[kind="primaryFormSubmit"] {width:100%; border-radius:10px;}
    .auth-dialog-banner {padding:18px 20px; border-radius:12px; background:linear-gradient(115deg,#163b82,#2563eb);color:white;margin-bottom:16px;}
    .auth-dialog-banner strong {display:block;font-size:20px;margin-bottom:5px;}
    .auth-dialog-banner span {font-size:14px;color:#edf4ff;}
    </style>
    <div class="auth-dialog-banner"><strong>Kết nối với cơ hội nghề nghiệp</strong>
    <span>Lưu việc làm, theo dõi ứng tuyển và quản lý hồ sơ của bạn.</span></div>"""), unsafe_allow_html=True)
    with st.container(key="auth_form_card"):

        from registration import registration_enabled, register_user
        if mode == "register" and registration_enabled():
            st.subheader("Đăng ký tài khoản")
            st.caption("Dùng email làm tên đăng nhập. Mật khẩu ít nhất 8 ký tự.")
            with st.form("auth_signup", clear_on_submit=True):
                signup_email = st.text_input("Email", max_chars=254)
                signup_password = st.text_input("Mật khẩu", type="password", max_chars=1024)
                signup_confirmation = st.text_input("Xác nhận mật khẩu", type="password", max_chars=1024)
                display_name = st.text_input("Tên hiển thị (không bắt buộc)", max_chars=100)
                signup_submitted = st.form_submit_button("Tạo tài khoản", type="primary", width="stretch")
            if signup_submitted:
                try:
                    # Keep bootstrap readiness semantics, but only fetch accounts
                    # when registration is actually submitted, never for browsing.
                    if not configured_users():
                        raise ValueError("Chưa cấu hình tài khoản. Vui lòng liên hệ quản trị viên.")
                    registered = register_user(signup_email, signup_password, signup_confirmation)
                except (StorageError, ValueError) as error:
                    st.error(message_vi(error))
                else:
                    signed_in = login(registered, signup_password)
                    st.session_state.auth_mode = "login"
                    st.session_state._auth_notice = (
                        "Tạo tài khoản và đăng nhập thành công." if signed_in
                        else "Tạo tài khoản thành công. Vui lòng đăng nhập.")
                    if not signed_in:
                        st.session_state.auth_login_email = registered
                        st.session_state._auth_open = True
                    if signed_in and display_name.strip():
                        from personal_service import update_profile
                        try:
                            update_profile(display_name, "")
                        except (StorageError, ValueError, PermissionError):
                            st.session_state._auth_notice += " Chưa lưu được tên hiển thị; bạn có thể cập nhật trong hồ sơ cá nhân."
                    st.rerun()
            st.caption("Bạn đã có tài khoản?")
            switch_column, cancel_column = st.columns([2, 1])
            if switch_column.button("Quay lại đăng nhập", key="auth_back_login"):
                st.session_state.auth_mode = "login"
                st.session_state._auth_open = True
                st.rerun()
            if cancel_column.button("Hủy", key="auth_close_login", on_click=_close_auth, width="stretch"):
                st.rerun()
        else:
            st.subheader("Đăng nhập")
            with st.form("auth_login", clear_on_submit=False):
                username = st.text_input("Email đăng nhập", max_chars=254, key="auth_login_email")
                password = st.text_input("Mật khẩu", type="password", max_chars=1024, key="auth_login_password")
                submitted = st.form_submit_button("Đăng nhập", type="primary", width="stretch")
            if submitted:
                if login(username, password):
                    st.session_state._auth_notice = "Đăng nhập thành công."
                    st.rerun()
                st.error(login_error_message())
            from account_security_ui import recovery_form
            recovery_form()
            if registration_enabled():
                st.caption("Bạn chưa có tài khoản?")
            switch_column, cancel_column = st.columns([2, 1])
            if registration_enabled():
                if switch_column.button("Đăng ký", key="auth_show_signup"):
                    st.session_state.auth_mode = "register"
                    st.session_state._auth_open = True
                    st.rerun()
            if cancel_column.button("Hủy", key="auth_close_login", on_click=_close_auth, width="stretch"):
                st.rerun()



def render_account_sidebar():
    user = current_user()
    panel = st.sidebar.container(key="auth_panel")
    with panel:
        notice = st.session_state.pop("_auth_notice", None)
        if notice:
            st.success(notice)
        if user:
            st.session_state.pop("_auth_panel_closed", None)
            st.write(f"Tài khoản: {user['email']} ({ROLE_LABELS[user['role']]})")
            if st.button("Đăng xuất", key="auth_logout"):
                logout()
                st.rerun()
            return
        mode = st.session_state.get("auth_mode", "login")
        is_open = (bool(st.session_state.pending_action) or mode == "register" or st.session_state.get("_auth_open", False)) and not st.session_state.get("_auth_panel_closed", False)
        st.caption("Bạn đang xem với tư cách khách.")
        if not is_open:
            st.button("Đăng nhập", key="auth_open_login", on_click=_open_auth, args=("login",), type="primary", width="stretch")
            from registration import registration_enabled
            if registration_enabled():
                st.button("Đăng ký", key="auth_open_signup", on_click=_open_auth, args=("register",), width="stretch")
    # Dialog is rendered outside sidebar context so its form is centered on the page.
    if is_open:
        account_dialog()
