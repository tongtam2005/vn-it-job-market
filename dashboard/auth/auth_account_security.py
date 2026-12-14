"""CAS account security operations. Mail features are opt-in; no migration on import."""
import hashlib
import hmac
import secrets
import time

from auth.auth_password_hash import hash_password, verify_password
from core.core_render_request_cache import fresh_operation
from storage.storage_s3_json_store import StorageError
from storage.storage_user_config import user_store, auth_config


def mail_enabled():
    config = auth_config()
    return config.get("email_enabled") is True and bool(config.get("email_sender"))


def _rotate(account):
    account["session_version"] = int(account.get("session_version", 0)) + 1
    account.pop("security_challenges", None)


def reserve_login_attempt(store, username):
    """Ten password comparisons per known account per five minutes, across sessions."""
    now = time.time()
    def change(data):
        account = data["accounts"].get(username)
        if not account or not account.get("enabled", True):
            return False
        window = account.get("login_window", {})
        if now - window.get("started", 0) >= 300:
            window = {"started": now, "attempts": 0}
        if window.get("attempts", 0) >= 10:
            return False
        window["attempts"] = window.get("attempts", 0) + 1
        account["login_window"] = window
        return True
    return store.update("accounts.json", {"accounts": {}}, change)


@fresh_operation
def change_password(old_password, password, confirmation):
    from auth.auth_session_login import require_role
    user = require_role("USER", "ADMIN")
    if password != confirmation or len(password) > 1024:
        raise ValueError("Mật khẩu xác nhận không khớp hoặc quá dài.")
    encoded = hash_password(password)
    def change(data):
        account = data["accounts"][user["username"]]
        if not account.get("enabled", True) or not verify_password(old_password, account["password_hash"]):
            raise ValueError("Mật khẩu hiện tại không đúng.")
        account["password_hash"] = encoded
        _rotate(account)
    user_store().update("accounts.json", {"accounts": {}}, change)


@fresh_operation
def set_user_enabled(username, enabled):
    from auth.auth_session_login import require_role
    actor = require_role("ADMIN")
    def change(data):
        accounts = data["accounts"]
        admin = accounts.get(actor["username"], {})
        if admin.get("role") != "ADMIN" or not admin.get("enabled", True):
            raise PermissionError("Bạn không có quyền quản lý tài khoản.")
        account = accounts.get(username)
        if not account or account.get("role") != "USER":
            raise ValueError("Chỉ được khóa hoặc mở tài khoản USER.")
        if account.get("enabled", True) != bool(enabled):
            account["enabled"] = bool(enabled)
            _rotate(account)
    user_store().update("accounts.json", {"accounts": {}}, change)


@fresh_operation
def update_user_account(username, enabled, password="", confirmation=""):
    """ADMIN changes USER status/password in one conditional S3 update."""
    from auth.auth_session_login import require_role
    actor = require_role("ADMIN")
    encoded = None
    if password or confirmation:
        if password != confirmation:
            raise ValueError("Mật khẩu xác nhận không khớp.")
        if len(password) > 1024:
            raise ValueError("Mật khẩu quá dài.")
        encoded = hash_password(password)

    def change(data):
        accounts = data["accounts"]
        admin = accounts.get(actor["username"], {})
        if admin.get("role") != "ADMIN" or not admin.get("enabled", True):
            raise PermissionError("Bạn không có quyền quản lý tài khoản.")
        account = accounts.get(username)
        if not account or account.get("role") != "USER":
            raise ValueError("Chỉ được cập nhật tài khoản USER.")
        changed = account.get("enabled", True) != bool(enabled) or encoded is not None
        account["enabled"] = bool(enabled)
        if encoded is not None:
            account["password_hash"] = encoded
        if changed:
            _rotate(account)
    user_store().update("accounts.json", {"accounts": {}}, change)


def _send(email, token, purpose):
    from core.core_aws_client_cache import get_client
    config = auth_config()
    subject = "Xác minh email" if purpose == "verify" else "Khôi phục mật khẩu"
    try:
        get_client("ses", config.get("email_region", "ap-southeast-1")).send_email(
            Source=config["email_sender"], Destination={"ToAddresses": [email]},
            Message={"Subject": {"Data": f"Vietnam IT Job Market — {subject}", "Charset": "UTF-8"},
                     "Body": {"Text": {"Data": f"Mã xác nhận của bạn:\n{token}\n\nMã có hiệu lực 10 phút và chỉ dùng một lần. Nếu không yêu cầu, bạn có thể bỏ qua email này.", "Charset": "UTF-8"}}})
    except Exception as error:
        raise StorageError("Chưa gửi được email. Vui lòng thử lại sau.") from error


@fresh_operation
def request_code(email, purpose):
    if not mail_enabled() or purpose not in ("reset", "verify"):
        raise ValueError("Chức năng email chưa được bật.")
    email = email.strip().lower()
    if len(email) > 254:
        raise ValueError("Email không hợp lệ.")
    store = user_store()
    matches = [(key, value) for key, value in store.accounts().items()
               if value.get("email", "").lower() == email and value.get("enabled", True)]
    if len(matches) != 1:
        return  # Caller always displays the same acknowledgement.
    username, initial = matches[0]
    if purpose == "verify":
        from auth.auth_session_login import require_role
        if require_role("USER", "ADMIN")["user_id"] != initial["user_id"]:
            raise PermissionError("Chỉ được xác minh email của bạn.")
    token = secrets.token_urlsafe(24)
    digest = hashlib.sha256(token.encode()).hexdigest()
    now = time.time()
    def change(data):
        account = data["accounts"][username]
        if not account.get("enabled", True) or account.get("email", "").lower() != email:
            return False
        challenges = account.setdefault("security_challenges", {})
        previous = challenges.get(purpose, {})
        if now - previous.get("issued_at", 0) < 60:
            return False
        challenges[purpose] = dict(digest=digest, issued_at=now, expires=now + 600,
                                   attempts=0, session_version=account.get("session_version", 0))
        return True
    if store.update("accounts.json", {"accounts": {}}, change):
        _send(email, token, purpose)


@fresh_operation
def confirm_code(email, token, purpose, password=None, confirmation=None):
    if not mail_enabled() or purpose not in ("reset", "verify"):
        raise ValueError("Chức năng email chưa được bật.")
    if purpose == "reset":
        if not isinstance(password, str) or password != confirmation or len(password) > 1024:
            raise ValueError("Mật khẩu xác nhận không khớp hoặc quá dài.")
        encoded = hash_password(password)
    email = email.strip().lower()
    actor_id = None
    if purpose == "verify":
        from auth.auth_session_login import require_role
        actor_id = require_role("USER", "ADMIN")["user_id"]
    digest = hashlib.sha256(token.strip().encode()).hexdigest()
    def change(data):
        matches = [a for a in data["accounts"].values() if a.get("email", "").lower() == email]
        if len(matches) != 1:
            return False
        account = matches[0]
        challenge = account.get("security_challenges", {}).get(purpose)
        if (not account.get("enabled", True) or not challenge or challenge["expires"] <= time.time()
                or challenge["attempts"] >= 5 or challenge["session_version"] != account.get("session_version", 0)
                or (actor_id is not None and account["user_id"] != actor_id)):
            return False
        challenge["attempts"] += 1  # Persist failed attempts as well as successful consumption.
        if not hmac.compare_digest(challenge["digest"], digest):
            return False
        if purpose == "reset":
            account["password_hash"] = encoded
            _rotate(account)
        else:
            account["security_challenges"].pop(purpose)
        account["email_verified"] = True
        return True
    if not user_store().update("accounts.json", {"accounts": {}}, change):
        raise ValueError("Mã không hợp lệ, đã hết hạn hoặc đã được sử dụng.")
