"""Exercise real DynamoDB transactions in owned temporary tables, never production job state."""
from pathlib import Path
import tempfile
import uuid

from deploy_moderation_phase3 import PROJECT
from dynamo_codec import encode_item
from dynamo_moderation_store import DynamoModerationStore, META_KEY
from moderation_store import ModerationStore
from s3_store import BUCKET


if __name__ == "__main__":
    import boto3
    session = boto3.Session(region_name="ap-southeast-1")
    ddb, s3 = session.client("dynamodb"), session.client("s3")
    token = uuid.uuid4().hex
    table = "vn-it-job-market-modcheck-" + token
    audit = table + "-audit"
    prefix = f"control/moderation-v3-verification/{token}/"
    created = []
    with tempfile.TemporaryDirectory() as directory:
        try:
            for name, is_audit in ((table, False), (audit, True)):
                # Unique names; CreateTable must succeed before a table is registered for cleanup.
                schema = [{"AttributeName": "event_group" if is_audit else "record_id", "KeyType": "HASH"}]
                if is_audit:
                    schema.append({"AttributeName": "event_key", "KeyType": "RANGE"})
                ddb.create_table(TableName=name, KeySchema=schema,
                    AttributeDefinitions=[{"AttributeName": key["AttributeName"], "AttributeType": "S"} for key in schema],
                    BillingMode="PAY_PER_REQUEST", DeletionProtectionEnabled=False,
                    Tags=[{"Key": "Project", "Value": PROJECT}, {"Key": "Purpose", "Value": "verification"}])
                created.append(name)
                ddb.get_waiter("table_exists").wait(TableName=name, WaiterConfig={"Delay": 1, "MaxAttempts": 90})
            ddb.put_item(TableName=table, Item=encode_item(dict(record_id=META_KEY, project=PROJECT,
                schema_version=1, status="READY", revision=0, deleted_count=0, audit_count=0,
                migration_id=token, audit_table=audit, projection_bucket=BUCKET, projection_prefix=prefix)))
            store = DynamoModerationStore(ddb, s3, table, audit, BUCKET, prefix)
            store._local_gate = ModerationStore(Path(directory) / "verification_gate.json")
            record = dict(job_id="synthetic_phase3_job", title="Synthetic", company="Verification", location="HCM",
                status="DELETED", is_deleted=True, deleted_at="2026-10-27T10:00:00+07:00", deleted_by="verification",
                previous_status="ACTIVE", reason="Manual moderation", details="")
            event = dict(event_id=str(uuid.uuid4()), action="DELETE_JOB", job_id=record["job_id"], admin_user_id="verification",
                         timestamp="2026-10-27T10:00:00+07:00", old_status="ACTIVE", new_status="DELETED", reason="Manual moderation")
            store.commit_delete(record, event)
            assert store.is_deleted(record["job_id"])
            assert store.deleted_ids_for([record["job_id"], "not_deleted"]) == {record["job_id"]}
            store.sync_projection()
            first = store.list_audit(limit=1)
            assert first["records"][0]["event_id"] == event["event_id"]
            restore_event = dict(event, event_id=str(uuid.uuid4()), action="RESTORE_JOB", old_status="DELETED", new_status="ACTIVE")
            store.commit_restore(record["job_id"], dict(job_id=record["job_id"], status="ACTIVE", is_deleted=False,
                                                       deleted_at=None, deleted_by=None), restore_event)
            store.sync_projection()
            assert not store.is_deleted(record["job_id"])
            page = store.list_audit(limit=1)
            following = store.list_audit(limit=1, cursor=page["next_cursor"])
            assert [page["records"][0]["revision"], following["records"][0]["revision"]] == [2, 1]
            assert store.metadata()["audit_count"] == 2
            print("LIVE_DYNAMO_TRANSACTION_OK: delete, audit, strong batch read, restore, pagination and S3 projection")
        finally:
            # Cleanup only exact resources whose creation succeeded in this process.
            for name in reversed(created):
                info = ddb.describe_table(TableName=name)["Table"]
                tags = {tag["Key"]: tag["Value"] for tag in ddb.list_tags_of_resource(ResourceArn=info["TableArn"]).get("Tags", [])}
                if not name.startswith("vn-it-job-market-modcheck-") or tags.get("Purpose") != "verification" or tags.get("Project") != PROJECT:
                    raise RuntimeError("Unexpected temporary table owner; refusing cleanup.")
                ddb.delete_table(TableName=name)
            s3.delete_object(Bucket=BUCKET, Key=prefix + "job_moderation.json")
            print("OWNED_VERIFICATION_RESOURCES_CLEANED")
