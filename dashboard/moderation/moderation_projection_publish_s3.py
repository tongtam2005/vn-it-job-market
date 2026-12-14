"""Publish a revisioned DynamoDB snapshot to S3 for Athena; never publish old over new."""
import json
from moderation.moderation_store_local_json import ModerationError
from moderation.moderation_store_s3 import error_code


def sync_projection(store):
    key = store.prefix + "job_moderation.json"
    for _ in range(5):
        meta = store.metadata()
        try:
            head = store.s3_client.head_object(Bucket=store.bucket, Key=key)
            headers = head.get("Metadata", {})
            if (headers.get("moderation_backend") == "dynamodb"
                    and headers.get("moderation_table") == store.table
                    and headers.get("moderation_revision") == str(meta["revision"])):
                return f"{meta['revision']}:{head['ETag']}"
        except Exception as error:
            if error_code(error) not in ("404", "NoSuchKey"):
                raise ModerationError("Không kiểm tra được snapshot Athena trên S3.") from error
        snapshot = store.snapshot()
        etag, existing = None, None
        try:
            response = store.s3_client.get_object(Bucket=store.bucket, Key=key)
            etag = response["ETag"]
            body = response["Body"]
            try:
                try:
                    existing = json.loads(body.read())
                except (ValueError, UnicodeError):
                    existing = None  # DynamoDB is authoritative and can repair a corrupt projection.
            finally:
                body.close()
        except Exception as error:
            if error_code(error) not in ("404", "NoSuchKey"):
                raise ModerationError("Không đọc được snapshot S3 để đồng bộ.") from error
        if (isinstance(existing, dict) and existing.get("backend") == "DYNAMODB"
                and existing.get("source_table") == store.table
                and existing.get("revision", -1) > snapshot["revision"]):
            # A publisher from another host already committed a newer snapshot.
            continue
        projection = dict(schema_version=2, backend="DYNAMODB", revision=snapshot["revision"],
            source_table=store.table, audit_table=store.audit_table, migration_id=snapshot["migration_id"],
            deleted_jobs=snapshot["deleted_jobs"], audit_log=[])
        condition = {"IfMatch": etag} if etag else {"IfNoneMatch": "*"}
        try:
            response = store.s3_client.put_object(Bucket=store.bucket, Key=key,
                Body=(json.dumps(projection, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8"),
                ContentType="application/json", ServerSideEncryption="AES256",
                Metadata={"moderation_backend": "dynamodb", "moderation_table": store.table,
                          "moderation_revision": str(snapshot["revision"])}, **condition)
        except Exception as error:
            if error_code(error) in ("412", "409", "PreconditionFailed", "ConditionalRequestConflict"):
                continue
            raise ModerationError("Đã có trạng thái DynamoDB nhưng snapshot Athena đang chờ đồng bộ S3.") from error
        if store.metadata()["revision"] != snapshot["revision"]:
            continue
        return f"{snapshot['revision']}:{(response or {}).get('ETag', '')}"
    raise ModerationError("Projection đang có cập nhật đồng thời; watcher sẽ thử đồng bộ lại.")
