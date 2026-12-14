"""ADMIN-only moderation service; actor identity is never accepted from the UI."""
from datetime import datetime, timedelta, timezone
import uuid
from core.core_render_request_cache import fresh_operation

from moderation.moderation_store_local_json import get_moderation_store as ModerationStore, ModerationError

REASONS = ("Duplicate", "Invalid data", "Spam", "Wrong parsing", "Manual moderation", "Other")


@fresh_operation
def _current_admin():
    from auth.auth_session_login import current_user
    user = current_user()
    if user is None or user["role"] != "ADMIN":
        raise PermissionError("Chỉ ADMIN được phép quản lý/xóa/khôi phục job.")
    return user


def _lookup_job(job_id):
    from datasource.datasource_jobs_athena_query import get_job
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
