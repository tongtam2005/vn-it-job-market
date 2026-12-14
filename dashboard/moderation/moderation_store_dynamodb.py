"""Strongly consistent moderation state and atomic, append-only audit transactions."""
from contextlib import contextmanager
import copy
import hashlib
import time

from storage.storage_dynamodb_codec import encode_item, decode_item
from moderation.moderation_store_local_json import ModerationStore, ModerationError, DEFAULT_PATH, validate_control
from moderation.moderation_store_s3 import error_code
from storage.storage_s3_json_store import BUCKET

STATE_TABLE = "vn-it-job-market-moderation"
AUDIT_TABLE = "vn-it-job-market-moderation-audit"
META_KEY = "META#CONTROL"
PROJECT = "vn-it-job-market"


class DynamoModerationStore:
    supports_job_guard = True

    def __init__(self, client=None, s3_client=None, table=STATE_TABLE, audit_table=AUDIT_TABLE,
                 bucket=BUCKET, prefix="control/moderation/", region="ap-southeast-1"):
        if client is None or s3_client is None:
            try:
                from core.core_aws_client_cache import get_client
                client = client or get_client("dynamodb", region)
                s3_client = s3_client or get_client("s3", region)
            except Exception as error:
                raise ModerationError("Không khởi tạo được kết nối moderation DynamoDB.") from error
        self.client, self.s3_client = client, s3_client
        self.table, self.audit_table = table, audit_table
        self.bucket, self.prefix = bucket, prefix.strip("/") + "/"
        self._local_gate = ModerationStore(DEFAULT_PATH.with_name("dynamo_moderation_gate.json"))
        self.projection_pending = False

    def _get(self, table, key):
        try:
            item = self.client.get_item(TableName=table, Key=encode_item(key), ConsistentRead=True).get("Item")
            return decode_item(item) if item else None
        except Exception as error:
            raise ModerationError("Không đọc được moderation DynamoDB. Kiểm tra kết nối/quyền AWS; không dùng control cũ.") from error

    def metadata(self):
        meta = self._get(self.table, {"record_id": META_KEY})
        if (not meta or meta.get("project") != PROJECT or meta.get("schema_version") != 1
                or meta.get("status") != "READY" or not isinstance(meta.get("revision"), int)
                or meta.get("audit_table") != self.audit_table
                or meta.get("projection_bucket") != self.bucket
                or meta.get("projection_prefix") != self.prefix):
            raise ModerationError("Moderation DynamoDB chưa sẵn sàng/khác cấu hình. Dừng thao tác job.")
        return meta

    def deleted_job(self, job_id):
        self.metadata()
        item = self._get(self.table, {"record_id": "JOB#" + job_id})
        return copy.deepcopy(item["payload"]) if item and item.get("is_deleted") is True else None

    def is_deleted(self, job_id):
        return self.deleted_job(job_id) is not None

    def snapshot(self, ids_only=False):
        for _ in range(4):
            meta = self.metadata()
            rows, cursor = [], None
            try:
                while True:
                    kwargs = dict(TableName=self.table, ConsistentRead=True,
                        FilterExpression="begins_with(record_id, :prefix) AND #deleted = :yes",
                        ExpressionAttributeNames={"#deleted": "is_deleted"},
                        ExpressionAttributeValues=encode_item({":prefix": "JOB#", ":yes": True}))
                    if ids_only:
                        # Preserve validation fields while avoiding titles/reasons/audit
                        # payload transfer for public-list membership checks.
                        kwargs["ExpressionAttributeNames"]["#status"] = "status"
                        kwargs["ProjectionExpression"] = "payload.job_id, payload.#status, payload.#deleted"
                    if cursor:
                        kwargs["ExclusiveStartKey"] = cursor
                    page = self.client.scan(**kwargs)
                    rows.extend(decode_item(item) for item in page.get("Items", []))
                    cursor = page.get("LastEvaluatedKey")
                    if not cursor:
                        break
            except Exception as error:
                raise ModerationError("Không đọc được snapshot moderation DynamoDB.") from error
            latest = self.metadata()
            if latest["revision"] != meta["revision"]:
                continue
            deleted = {row["payload"]["job_id"]: row["payload"] for row in rows}
            if len(deleted) != meta["deleted_count"]:
                raise ModerationError("Số tombstone DynamoDB không khớp metadata. Không xuất snapshot thiếu dữ liệu.")
            result = dict(schema_version=1, deleted_jobs=deleted, audit_log=[],
                          revision=meta["revision"], audit_count=meta["audit_count"], migration_id=meta["migration_id"])
            return validate_control(result)
        raise ModerationError("Moderation đang thay đổi liên tục. Vui lòng thử lại.")

    def read(self):
        # Audit is paginated separately, never copied into every state read.
        return self.snapshot()

    def deleted_ids(self):
        return set(self.snapshot()["deleted_jobs"])

    def deleted_ids_for(self, job_ids):
        ids = list(dict.fromkeys(job_ids))
        for _ in range(4):
            meta = self.metadata()
            before = meta["revision"]
            if meta["deleted_count"] == 0:
                if self.metadata()["revision"] == before:
                    return set()
                continue
            deleted = set()
            try:
                for start in range(0, len(ids), 100):
                    request = {self.table: {"Keys": [encode_item({"record_id": "JOB#" + job_id}) for job_id in ids[start:start + 100]], "ConsistentRead": True}}
                    for attempt in range(5):
                        response = self.client.batch_get_item(RequestItems=request)
                        for item in response.get("Responses", {}).get(self.table, []):
                            row = decode_item(item)
                            if row.get("is_deleted") is True:
                                deleted.add(row["payload"]["job_id"])
                        request = response.get("UnprocessedKeys", {})
                        if not request:
                            break
                        time.sleep(0.05 * (attempt + 1))
                    if request:
                        raise ModerationError("DynamoDB chưa xử lý hết batch; không dùng kết quả thiếu.")
            except ModerationError:
                raise
            except Exception as error:
                raise ModerationError("Không kiểm tra được trạng thái job từ DynamoDB.") from error
            if self.metadata()["revision"] == before:
                return deleted
        raise ModerationError("Moderation đang thay đổi. Tải lại danh sách để kiểm tra trạng thái mới.")

    @contextmanager
    def guard(self, job_id=None):
        with self._local_gate.guard():
            if job_id is None:
                yield self.snapshot()
            else:
                record = self.deleted_job(job_id)
                yield {"deleted_jobs": {job_id: record} if record else {}}

    def list_audit(self, limit=50, cursor=None):
        self.metadata()
        if not 1 <= limit <= 100:
            raise ValueError("Audit page size must be between 1 and 100.")
        kwargs = dict(TableName=self.audit_table, ConsistentRead=True, Limit=limit,
                      KeyConditionExpression="event_group = :group",
                      ExpressionAttributeValues=encode_item({":group": "AUDIT"}), ScanIndexForward=False)
        if cursor:
            kwargs["ExclusiveStartKey"] = cursor
        try:
            response = self.client.query(**kwargs)
            items = [decode_item(item) for item in response.get("Items", [])]
            return {"records": [dict(row["event"], revision=row["revision"]) for row in items],
                    "next_cursor": response.get("LastEvaluatedKey")}
        except Exception as error:
            raise ModerationError("Không đọc được audit DynamoDB.") from error

    def _commit(self, job_id, payload, event, deleted):
        with self._local_gate.guard():
            for attempt in range(5):
                meta = self.metadata()
                old = self._get(self.table, {"record_id": "JOB#" + job_id})
                was_deleted = bool(old and old.get("is_deleted"))
                if deleted == was_deleted:
                    raise ValueError("Job đã bị xóa." if deleted else "Job không nằm trong danh sách đã xóa.")
                if not deleted:
                    previous = old["payload"]
                    event = dict(event, reason=previous["reason"], details=previous.get("details", ""),
                                 title=previous["title"], company=previous["company"])
                revision = meta["revision"] + 1
                event_key = f"{revision:020d}#{event['event_id']}"
                state = dict(record_id="JOB#" + job_id, version=revision, is_deleted=deleted, payload=payload)
                audit = dict(event_group="AUDIT", event_key=event_key, revision=revision, event=event)
                condition = "attribute_not_exists(record_id)" if old is None else "#version = :old"
                job_put = dict(TableName=self.table, Item=encode_item(state), ConditionExpression=condition)
                if old is not None:
                    job_put.update(ExpressionAttributeNames={"#version": "version"},
                                   ExpressionAttributeValues=encode_item({":old": old["version"]}))
                transactions = [
                    {"Update": dict(TableName=self.table, Key=encode_item({"record_id": META_KEY}),
                        UpdateExpression="SET #rev = :new, deleted_count = :dc, audit_count = :ac, updated_at = :ts",
                        ConditionExpression="#status = :ready AND #rev = :old",
                        ExpressionAttributeNames={"#rev": "revision", "#status": "status"},
                        ExpressionAttributeValues=encode_item({":new": revision, ":dc": meta["deleted_count"] + (1 if deleted else -1),
                            ":ac": meta["audit_count"] + 1, ":ts": event["timestamp"], ":ready": "READY", ":old": meta["revision"]}))},
                    {"Put": job_put},
                    {"Put": dict(TableName=self.audit_table, Item=encode_item(audit),
                                 ConditionExpression="attribute_not_exists(event_group) AND attribute_not_exists(event_key)")},
                ]
                token = hashlib.sha256(f"{event['event_id']}:{meta['revision']}".encode()).hexdigest()[:36]
                try:
                    self.client.transact_write_items(TransactItems=transactions, ClientRequestToken=token)
                    return payload
                except Exception as error:
                    # Resolve a lost success response without adding the event a second time.
                    existing = self._get(self.audit_table, {"event_group": "AUDIT", "event_key": event_key})
                    if existing and existing["event"].get("event_id") == event["event_id"]:
                        return payload
                    if error_code(error) not in ("TransactionCanceledException", "TransactionConflictException", "ConditionalCheckFailedException"):
                        raise ModerationError("Transaction moderation/audit thất bại; không ghi trạng thái đơn lẻ.") from error
                    time.sleep(0.05 * (attempt + 1))
            raise ModerationError("Job đang được quản trị ở phiên khác. Vui lòng tải lại.")

    def commit_delete(self, record, event):
        return self._commit(record["job_id"], record, event, True)

    def commit_restore(self, job_id, result, event):
        return self._commit(job_id, result, event, False)

    def sync_projection(self):
        from moderation.moderation_projection_publish_s3 import sync_projection
        return sync_projection(self)

    def signature(self):
        revision = self.metadata()["revision"]
        try:
            published = self.sync_projection()
        except ModerationError:
            published = "pending"
        return ("dynamodb", revision, published)
