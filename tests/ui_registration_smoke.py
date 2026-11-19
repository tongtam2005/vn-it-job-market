"""Offline real Streamlit auth navigation, signup and session regression checks."""
from pathlib import Path
import sys
import types
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from streamlit.testing.v1 import AppTest
from s3_store import S3Store
from passwords import hash_password
from test_s3_store import FakeS3

fixture = types.ModuleType("registration_fixture")
fixture.store = S3Store(client=FakeS3())
fixture.enabled = True
fixture.force_signin_failure = False
import auth
fixture.real_login = auth.login
fixture.store.create_account("admin", hash_password("admin-password"), "admin@example.com", "ADMIN", bootstrap=True)
sys.modules["registration_fixture"] = fixture
source = """
import streamlit as st
import user_storage
import registration
import auth
import registration_fixture as fixture
user_storage.auth_config = lambda: {"backend": "s3", "allow_registration": fixture.enabled}
registration.auth_config = user_storage.auth_config
user_storage.user_store = lambda: fixture.store
registration.user_store = lambda: fixture.store
auth.login = (lambda *args: False) if fixture.force_signin_failure else fixture.real_login
auth.render_account_sidebar()
st.title("Tổng quan thị trường")
"""

def visit(action=None):
    app = AppTest.from_string(source, default_timeout=20)
    if action:
        app.session_state.selected_job_id = "job-123"
        app.session_state.pending_action = action
    app.run()
    if not action:
        assert not app.text_input, "Guest must not render a login form before opening it"
        app.button(key="auth_open_login").click().run()
    return app

def button(app, label):
    return next(widget for widget in app.button if widget.label == label)

def field(app, label):
    return next(widget for widget in app.text_input if widget.label == label)

# Same region, one form at a time; both directions preserve the selected job/action.
for action in ("save", "apply"):
    test = visit(action)
    assert not test.exception
    assert any(t.value == "Tổng quan thị trường" for t in test.title)
    assert not any(b.label == "Tạo tài khoản" for b in test.button)
    button(test, "Đăng ký").click().run()
    assert not test.exception
    assert any(b.label == "Tạo tài khoản" for b in test.button)
    assert not any(b.label == "Đăng nhập" for b in test.button)
    button(test, "Quay lại đăng nhập").click().run()
    assert not test.exception
    assert not any(b.label == "Tạo tài khoản" for b in test.button)
    assert test.session_state.selected_job_id == "job-123"
    assert test.session_state.pending_action == action
    button(test, "Đăng ký").click().run()
    email = action + "@example.com"
    for label, value in (("Email", email), ("Mật khẩu", "abcdefgh"),
                         ("Xác nhận mật khẩu", "abcdefgh"), ("Tên hiển thị (không bắt buộc)", "Người thử nghiệm")):
        field(test, label).set_value(value)
    button(test, "Tạo tài khoản").click().run()
    assert not test.exception, [e.message for e in test.exception]
    assert not test.error, [e.value for e in test.error]
    assert test.session_state.logged_in is True
    assert test.session_state.role == "USER"
    assert test.session_state.selected_job_id == "job-123"
    assert test.session_state.pending_action == action
    account = fixture.store.accounts()[email]
    assert account["role"] == "USER"
    assert fixture.store.state(account["user_id"])["profile"]["display_name"] == "Người thử nghiệm"
    assert any("Tạo tài khoản" in message.value for message in test.success)
print("AUTH_NAVIGATION_AND_SIGNUP_OK: both directions, USER role, profile, pending save/apply")

for email, password, role in (("SAVE@EXAMPLE.COM", "abcdefgh", "USER"),
                              ("admin@example.com", "admin-password", "ADMIN")):
    fresh = visit()
    field(fresh, "Email đăng nhập").set_value(email)
    field(fresh, "Mật khẩu").set_value(password)
    button(fresh, "Đăng nhập").click().run()
    assert not fresh.exception
    assert fresh.session_state.logged_in is True
    assert fresh.session_state.role == role
    assert any(("Quản trị viên" if role == "ADMIN" else "Người dùng") in str(w.value) for w in fresh.markdown)
    fresh.button(key="auth_logout").click().run()
    assert not fresh.exception and fresh.session_state.logged_in is False
    assert any(b.key == "auth_open_login" for b in fresh.button)
print("USER_AND_ADMIN_EMAIL_LOGIN_OK")

retry = visit()
field(retry, "Email đăng nhập").set_value("save@example.com")
field(retry, "Mật khẩu").set_value("wrong-password")
button(retry, "Đăng nhập").click().run()
assert not retry.exception
assert any("Email hoặc mật khẩu chưa đúng" in error.value for error in retry.error)
assert field(retry, "Email đăng nhập").value == "save@example.com"
retry.session_state._login_retry_at = 0
field(retry, "Mật khẩu").set_value("abcdefgh")
button(retry, "Đăng nhập").click().run()
assert not retry.exception and retry.session_state.logged_in is True
print("LOGIN_RETRY_OK")

# If immediate sign-in is unavailable, keep the new account and return to login.
fixture.force_signin_failure = True
fallback = visit()
button(fallback, "Đăng ký").click().run()
for label, value in (("Email", "fallback@example.com"), ("Mật khẩu", "abcdefgh"), ("Xác nhận mật khẩu", "abcdefgh")):
    field(fallback, label).set_value(value)
button(fallback, "Tạo tài khoản").click().run()
assert not fallback.exception, [e.message for e in fallback.exception]
assert not fallback.session_state.logged_in
assert field(fallback, "Email đăng nhập").value == "fallback@example.com"
assert fixture.store.accounts()["fallback@example.com"]["role"] == "USER"
assert any("Vui lòng đăng nhập" in m.value for m in fallback.success)
fixture.force_signin_failure = False
print("REGISTRATION_LOGIN_FALLBACK_PREFILLS_EMAIL_OK")

fixture.enabled = False
disabled = visit()
assert not any(b.label == "Đăng ký" for b in disabled.button)
assert any(b.label == "Đăng nhập" for b in disabled.button)
print("REGISTRATION_DISABLED_REMAINS_ENFORCED")

# Sidebar signup shortcut opens the centered form directly; closing hides it.
fixture.enabled = True
direct = AppTest.from_string(source, default_timeout=20).run()
direct.button(key="auth_open_signup").click().run()
assert not direct.exception
assert any(b.label == "Tạo tài khoản" for b in direct.button)
assert not direct.sidebar.text_input
assert any("auth-dialog-banner" in str(m.value) for m in direct.markdown)
direct.button(key="auth_close_login").click().run()
assert not direct.exception and not direct.text_input
assert any(b.key == "auth_open_login" for b in direct.button)
print("AUTH_CENTERED_DIALOG_DIRECT_SIGNUP_AND_CLOSE_OK")
