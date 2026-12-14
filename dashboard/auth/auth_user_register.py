"""Public registration always creates USER accounts; never accepts a role input."""
import re
import time

from auth.auth_password_hash import hash_password
from storage.storage_user_config import auth_config, user_store


def registration_enabled():
    config = auth_config()
    backend = config.get("backend", "secrets" if "users" in config else "s3")
    return backend == "s3" and config.get("allow_registration", True) is True


def register_user(email, password, confirmation):
    import streamlit as st
    if not registration_enabled():
        raise ValueError("Chức năng tự đăng ký chưa được bật.")
    if time.monotonic() < st.session_state.get("_signup_retry_at", 0):
        raise ValueError("Vui lòng chờ một chút trước khi đăng ký lại.")
    st.session_state._signup_retry_at = time.monotonic() + 5
    email = email.strip().lower()
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Email không hợp lệ.")
    if password != confirmation:
        raise ValueError("Mật khẩu không khớp.")
    if len(password) > 1024:
        raise ValueError("Mật khẩu quá dài.")
    encoded = hash_password(password)
    user_store().create_account(email, encoded, email, role="USER")
    st.session_state._signup_retry_at = time.monotonic() + 60
    return email
