"""S3 moderation state shared directly with Athena, with atomic state/audit CAS writes."""
from contextlib import contextmanager
import copy
import json

from moderation.moderation_store_local_json import ModerationStore, ModerationError, DEFAULT_PATH, validate_control

STATE_FILE = "job_moderation.json"


def error_code(error):
    return str(getattr(error, "response", {}).get("Error", {}).get("Code", ""))


class S3ModerationStore:
    def __init__(self, client=None, bucket=None, prefix="control/moderation/"):
        from storage.storage_s3_json_store import BUCKET
        self.bucket = bucket or BUCKET
        self.prefix = prefix.strip("/") + "/"
        self.key = self.prefix + STATE_FILE
        if client is None:
            try:
                from core.core_aws_client_cache import get_client
                client = get_client("s3")
            except Exception as error:
                raise ModerationError("Không khởi tạo được kết nối moderation S3.") from error
        self.client = client
        # Serializes Save/Apply with moderation on the same host; cross-host state uses ETags.
        self._local_gate = ModerationStore(DEFAULT_PATH.with_name("s3_moderation_gate.json"))

    def _storage_error(self, error):
        code = error_code(error)
        if code in ("ExpiredToken", "ExpiredTokenException", "RequestExpired"):
            return ModerationError("Phiên AWS hết hạn. Gia hạn aws login rồi bấm Kết nối lại AWS.")
        if code in ("NoSuchKey", "404"):
            return ModerationError("Control S3 chưa tồn tại. Dừng hiển thị/thao tác job; cần chạy triển khai Phase 2.")
        return ModerationError("Không truy cập được control S3; dừng hiển thị/thao tác job để bảo vệ trạng thái xóa.")

    def read_version(self):
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=self.key)
            body = response["Body"]
            try:
                data = json.loads(body.read())
            finally:
                body.close()
            return validate_control(data), response["ETag"]
        except ModerationError:
            raise
        except Exception as error:
            raise self._storage_error(error) from error

    def read(self):
        return copy.deepcopy(self.read_version()[0])

    def signature(self):
        try:
            return self.client.head_object(Bucket=self.bucket, Key=self.key)["ETag"]
        except Exception as error:
            raise self._storage_error(error) from error

    @contextmanager
    def guard(self):
        with self._local_gate.guard():
            yield self.read()

    def update(self, change):
        with self._local_gate.guard():
            for _ in range(5):
                data, etag = self.read_version()
                result = change(data)
                validate_control(data)
                try:
                    # One line is required by Hive JSON SerDe. This is the exact object Athena reads.
                    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
                    self.client.put_object(Bucket=self.bucket, Key=self.key, Body=payload.encode("utf-8"),
                        ContentType="application/json", ServerSideEncryption="AES256", IfMatch=etag)
                    return result
                except Exception as error:
                    if error_code(error) not in ("PreconditionFailed", "ConditionalRequestConflict", "412", "409"):
                        raise self._storage_error(error) from error
            raise ModerationError("Control vừa bị cập nhật ở phiên khác. Vui lòng thử lại; không ghi đè dữ liệu mới.")

    def deleted_ids(self):
        return set(self.read()["deleted_jobs"])


def initialize_shared_control(client, bucket, prefix, local_data):
    """Create once; never overwrite a distinct remote control during migration."""
    store = S3ModerationStore(client=client, bucket=bucket, prefix=prefix)
    data = validate_control(copy.deepcopy(local_data))
    try:
        payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
        client.put_object(Bucket=bucket, Key=store.key, Body=payload.encode("utf-8"),
                          ContentType="application/json", ServerSideEncryption="AES256", IfNoneMatch="*")
    except Exception as error:
        if error_code(error) not in ("PreconditionFailed", "ConditionalRequestConflict", "412", "409"):
            raise store._storage_error(error) from error
        existing = store.read()
        if (data["deleted_jobs"] or data["audit_log"]) and existing != data:
            raise ModerationError("Local và S3 có control khác nhau. Dừng migration, không ghi đè hoặc tự gộp audit.")
        return existing
    return store.read()
