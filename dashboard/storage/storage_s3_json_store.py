"""Private S3 JSON storage with conditional writes to prevent lost updates."""
import copy
from datetime import datetime, timezone
import hashlib
import json
import uuid
from core.core_render_request_cache import memo_read, fresh_reads, invalidate_s3_object

BUCKET = "vn-it-job-market-data-381924757765-ap-southeast-1-an"
STATUSES = ("SAVED", "APPLIED", "INTERVIEW", "REJECTED", "ACCEPTED")


class StorageError(RuntimeError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


class S3Store:
    def __init__(self, client=None, bucket=BUCKET, prefix="users/"):
        if client is None:
            try:
                from core.core_aws_client_cache import get_client
                client = get_client("s3")
            except Exception as error:
                raise StorageError("Chưa thể khởi tạo kết nối S3.") from error
        self.client, self.bucket = client, bucket
        self.prefix = prefix.strip("/") + "/"

    def read(self, key, default):
        identity = ("s3", id(self.client), self.bucket, self.prefix + key)
        return memo_read(identity, lambda: self._read_uncached(key, default), cache_if=lambda result: result[1] is not None)

    def _read_uncached(self, key, default):
        try:
            result = self.client.get_object(Bucket=self.bucket, Key=self.prefix + key)
            body = result["Body"]
            try:
                data = json.loads(body.read())
            finally:
                body.close()
            if not isinstance(data, dict):
                raise StorageError("Dữ liệu S3 không hợp lệ.")
            return data, result["ETag"]
        except StorageError:
            raise
        except Exception as error:
            code = getattr(error, "response", {}).get("Error", {}).get("Code")
            if code in ("NoSuchKey", "404"):
                return copy.deepcopy(default), None
            if code in ("ExpiredToken", "ExpiredTokenException", "RequestExpired"):
                raise StorageError("Phiên AWS đã hết hạn. Gia hạn bằng aws login trên máy rồi bấm Kết nối lại AWS.") from error
            raise StorageError("Không thể đọc dữ liệu người dùng trên S3.") from error

    def update(self, key, default, change):
        for _ in range(5):
            # CAS retries MUST reread S3, never a memoized ETag/body.
            with fresh_reads():
                data, etag = self.read(key, default)
            result = change(data)
            condition = {"IfMatch": etag} if etag else {"IfNoneMatch": "*"}
            try:
                self.client.put_object(Bucket=self.bucket, Key=self.prefix + key,
                    Body=json.dumps(data, ensure_ascii=False).encode("utf-8"),
                    ContentType="application/json", ServerSideEncryption="AES256", **condition)
                invalidate_s3_object(self.bucket, self.prefix + key)
                return result
            except Exception as error:
                code = getattr(error, "response", {}).get("Error", {}).get("Code")
                if code not in ("PreconditionFailed", "ConditionalRequestConflict", "412", "409"):
                    raise StorageError("Không thể ghi dữ liệu người dùng lên S3.") from error
        raise StorageError("Dữ liệu vừa thay đổi ở phiên khác. Vui lòng thử lại.")

    def accounts(self):
        data = self.read("accounts.json", {"accounts": {}})[0]
        if not isinstance(data.get("accounts"), dict):
            raise StorageError("Kho tài khoản S3 không hợp lệ.")
        return data["accounts"]

    def create_account(self, username, password_hash, email, role="USER", bootstrap=False):
        import re
        if not (re.fullmatch(r"[a-z0-9_]{3,64}", username) or
                (username == email.strip().lower() and len(username) <= 254
                 and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", username))):
            raise ValueError("Tên đăng nhập phải là email hợp lệ hoặc username cũ.")
        if role not in ("USER", "ADMIN") or (role == "ADMIN" and not bootstrap):
            raise ValueError("Chỉ công cụ khởi tạo được tạo ADMIN.")
        account = dict(user_id=str(uuid.uuid4()), email=email, role=role,
                       password_hash=password_hash, created_at=now(), enabled=True)
        def change(data):
            accounts = data["accounts"]
            if bootstrap and accounts:
                raise ValueError("Đã có tài khoản; không thể khởi tạo ADMIN lần nữa.")
            if username in accounts or any(
                str(existing.get("email", "")).strip().lower() == email.strip().lower()
                for existing in accounts.values()
            ):
                raise ValueError("Tên đăng nhập hoặc email đã được sử dụng.")
            accounts[username] = account
        self.update("accounts.json", {"accounts": {}}, change)

    def state_key(self, user_id):
        digest = hashlib.sha256(user_id.encode("utf-8")).hexdigest()
        return f"activity/{digest}.json"

    def state(self, user_id):
        data = self.read(self.state_key(user_id), {"saved": {}, "applications": {}, "profile": {}})[0]
        if not all(isinstance(data.get(key), dict) for key in ("saved", "applications", "profile")):
            raise StorageError("Dữ liệu cá nhân S3 không hợp lệ.")
        return data

    def mutate_state(self, user_id, change):
        return self.update(self.state_key(user_id), {"saved": {}, "applications": {}, "profile": {}}, change)

    def is_saved(self, user_id, job_id):
        return job_id in self.state(user_id)["saved"]

    def save(self, user_id, job_id, summary=None):
        def change(data):
            data["saved"].setdefault(job_id, dict(user_id=user_id, job_id=job_id, saved_at=now()))
            if summary:
                data["saved"][job_id]["job_summary"] = dict(summary)
        self.mutate_state(user_id, change)

    def unsave(self, user_id, job_id):
        self.mutate_state(user_id, lambda data: data["saved"].pop(job_id, None))

    def apply(self, user_id, job_id, summary=None):
        def change(data):
            record = data["applications"].setdefault(job_id, dict(application_id=str(uuid.uuid4()),
                user_id=user_id, job_id=job_id, applied_at=now(), status="APPLIED"))
            if summary:
                record["job_summary"] = dict(summary)
            return record
        return self.mutate_state(user_id, change)

    def application(self, user_id, job_id):
        return self.state(user_id)["applications"].get(job_id)

    def update_status(self, user_id, job_id, status):
        if status not in STATUSES:
            raise ValueError("Trạng thái không hợp lệ.")
        def change(data):
            if job_id not in data["applications"]:
                raise ValueError("Không tìm thấy lịch sử ứng tuyển.")
            data["applications"][job_id]["status"] = status
        self.mutate_state(user_id, change)

    def save_profile(self, user_id, display_name, bio):
        if len(display_name) > 100 or len(bio) > 2000:
            raise ValueError("Thông tin hồ sơ quá dài.")
        def change(data):
            data["profile"] = dict(display_name=display_name.strip(), bio=bio.strip(), updated_at=now())
        self.mutate_state(user_id, change)



