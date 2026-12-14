"""Authenticated actions: identity is always resolved from the server session."""
from auth.auth_session_login import current_user
from storage.storage_user_config import user_store
from moderation.moderation_store_local_json import get_moderation_store as ModerationStore
from core.core_render_request_cache import fresh_operation


@fresh_operation
def perform_action(action, job_id, store=None, summary=None):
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
                store.save(user["user_id"], job_id, summary=summary) if summary else store.save(user["user_id"], job_id)
            else:
                return store.apply(user["user_id"], job_id, summary=summary) if summary else store.apply(user["user_id"], job_id)


