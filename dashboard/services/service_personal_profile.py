"""Personal operations always obtain ownership from the authenticated session."""
from auth.auth_session_login import current_user, require_role
from auth.auth_password_hash import hash_password
from storage.storage_user_config import user_store
from core.core_render_request_cache import fresh_operation, profiled


def personal_context():
    user = current_user()
    if user is None:
        raise PermissionError("Bạn cần đăng nhập.")
    return user, user_store()


@profiled("read.personal_state")
def personal_state():
    user, store = personal_context()
    return store.state(user["user_id"])


@fresh_operation
def update_application(job_id, status):
    user, store = personal_context()
    store.update_status(user["user_id"], job_id, status)


@fresh_operation
def update_profile(display_name, bio):
    user, store = personal_context()
    store.save_profile(user["user_id"], display_name, bio)


@fresh_operation
def create_user(username, password, email):
    require_role("ADMIN")
    username = username.strip().lower()
    email = email.strip()
    if len(email) > 254 or "@" not in email or any(c.isspace() for c in email):
        raise ValueError("Email không hợp lệ.")
    user_store().create_account(username, hash_password(password), email, role="USER")
