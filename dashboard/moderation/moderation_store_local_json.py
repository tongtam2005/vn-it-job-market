"""Local moderation state and audit in one atomic, process-locked JSON document."""
from contextlib import contextmanager
import copy
import json
import os
from pathlib import Path
import tempfile
import threading
import time

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "control" / "job_moderation.json"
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
    from moderation.moderation_backend_config import moderation_settings
    settings = moderation_settings()
    if settings["backend"] == "dynamodb":
        from moderation.moderation_store_dynamodb import DynamoModerationStore
        return DynamoModerationStore(table=settings["dynamodb_table"], audit_table=settings["audit_table"],
            bucket=settings["s3_bucket"], prefix=settings["s3_prefix"], region=settings["region"])
    if settings["backend"] == "s3":
        from moderation.moderation_store_s3 import S3ModerationStore
        return S3ModerationStore(bucket=settings["s3_bucket"], prefix=settings["s3_prefix"])
    return ModerationStore()


def is_job_deleted(job_id):
    store = get_moderation_store()
    return store.is_deleted(job_id) if hasattr(store, "is_deleted") else job_id in store.deleted_ids()


def filter_public_jobs(jobs, store=None):
    """Read control on every rerun, independently of Athena's cached job data."""
    store = store or get_moderation_store()
    ids = jobs["job_id"].tolist() if "job_id" in jobs.columns else []
    try:
        from moderation.moderation_deleted_ids_cache import display_deleted_ids
    except (ImportError, AttributeError):
        # Headless/minimal test environments retain the original authoritative read.
        deleted = store.deleted_ids_for(ids) if hasattr(store, "deleted_ids_for") else store.deleted_ids()
    else:
        deleted = display_deleted_ids(store, ids)
    result = jobs.copy()
    if result.empty:
        return result
    result = result[result["status"] == "ACTIVE"]
    if "is_deleted" in result.columns:
        source_deleted = result["is_deleted"].fillna(False).astype(str).str.lower().isin(("true", "1"))
        result = result[~source_deleted]
    return result[~result["job_id"].isin(deleted)].copy()
