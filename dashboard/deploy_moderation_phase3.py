"""Provision and migrate moderation to DynamoDB without losing old S3 control/audit."""
import argparse
import base64
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import time
import tomllib
import uuid

from athena_admin import execute_athena, DATABASE
from deploy_moderation_phase2 import atomic_text, mark_view_owned, sql_fingerprint, verify_existing_table, PREFIX
from dynamo_codec import encode_item, decode_item
from dynamo_moderation_store import DynamoModerationStore, META_KEY, PROJECT, STATE_TABLE, AUDIT_TABLE
from moderation_store import validate_control, DEFAULT_PATH
from s3_moderation_store import error_code
from s3_store import BUCKET

ROOT = Path(__file__).resolve().parents[1]
OWNER = "vn-it-job-market-phase3"
SQL_FILES = (
    ("itviec_moderation_control_v3", "create_itviec_moderation_v3_table.sql"),
    ("itviec_deleted_jobs_v3", "create_itviec_deleted_jobs_v3_view.sql"),
    ("itviec_active_jobs_v3", "create_itviec_active_jobs_v3_view.sql"),
    ("itviec_active_job_skills_v3", "create_itviec_active_skills_v3_view.sql"),
)
ALIASES = (
    ("itviec_deleted_jobs", "alias_itviec_deleted_jobs_v3.sql", "create_itviec_deleted_jobs_view.sql"),
    ("itviec_active_jobs", "alias_itviec_active_jobs_v3.sql", "create_itviec_active_jobs_view.sql"),
    ("itviec_active_job_skills", "alias_itviec_active_job_skills_v3.sql", "create_itviec_active_skills_view.sql"),
)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def get_item(client, table, key):
    item = client.get_item(TableName=table, Key=encode_item(key), ConsistentRead=True).get("Item")
    return decode_item(item) if item else None


def provision_table(client, name, audit=False, protect=True):
    schema = [{"AttributeName": "event_group" if audit else "record_id", "KeyType": "HASH"}]
    if audit:
        schema.append({"AttributeName": "event_key", "KeyType": "RANGE"})
    purpose = "moderation-audit" if audit else "moderation-state"
    try:
        table = client.describe_table(TableName=name)["Table"]
        tags = {tag["Key"]: tag["Value"] for tag in client.list_tags_of_resource(ResourceArn=table["TableArn"]).get("Tags", [])}
        if tags.get("Project") != PROJECT or tags.get("Purpose") != purpose or table["KeySchema"] != schema:
            raise RuntimeError(f"Existing DynamoDB table {name} has a different owner/schema; refusing overwrite.")
    except Exception as error:
        if error_code(error) != "ResourceNotFoundException":
            raise
        client.create_table(TableName=name, KeySchema=schema,
            AttributeDefinitions=[{"AttributeName": key["AttributeName"], "AttributeType": "S"} for key in schema],
            BillingMode="PAY_PER_REQUEST", DeletionProtectionEnabled=protect,
            Tags=[{"Key": "Project", "Value": PROJECT}, {"Key": "Purpose", "Value": purpose}])
        print("DYNAMODB_CREATING", name, flush=True)
    deadline = time.monotonic() + 180
    while True:
        table = client.describe_table(TableName=name)["Table"]
        if table["TableStatus"] == "ACTIVE":
            break
        if time.monotonic() > deadline:
            raise TimeoutError(f"DynamoDB table not active: {name}")
        time.sleep(1)
    if protect and not table.get("DeletionProtectionEnabled"):
        client.update_table(TableName=name, DeletionProtectionEnabled=True)
    if protect:
        backup_deadline = time.monotonic() + 180
        waiting = False
        while True:
            try:
                client.update_continuous_backups(TableName=name, PointInTimeRecoverySpecification={"PointInTimeRecoveryEnabled": True})
                break
            except Exception as error:
                if error_code(error) != "ContinuousBackupsUnavailableException" or time.monotonic() > backup_deadline:
                    raise
                if not waiting:
                    print("DYNAMODB_WAITING_FOR_BACKUP_SERVICE", name, flush=True)
                    waiting = True
                time.sleep(2)
        while True:
            backup = client.describe_continuous_backups(TableName=name)["ContinuousBackupsDescription"]
            if backup.get("PointInTimeRecoveryDescription", {}).get("PointInTimeRecoveryStatus") == "ENABLED":
                break
            if time.monotonic() > backup_deadline:
                raise TimeoutError(f"DynamoDB PITR not enabled: {name}")
            time.sleep(1)
    print("DYNAMODB_READY", name, flush=True)


def read_s3(client, key):
    response = client.get_object(Bucket=BUCKET, Key=key)
    body = response["Body"]
    try:
        raw = body.read()
    finally:
        body.close()
    return raw, response["ETag"]


def put_once(client, table, item):
    try:
        client.put_item(TableName=table, Item=encode_item(item),
                        ConditionExpression="attribute_not_exists(event_group)" if "event_group" in item else "attribute_not_exists(record_id)")
    except Exception as error:
        if error_code(error) != "ConditionalCheckFailedException":
            raise
        key = {key: item[key] for key in (("event_group", "event_key") if "event_group" in item else ("record_id",))}
        if get_item(client, table, key) != item:
            raise RuntimeError("Existing DynamoDB item differs from migration seed; refusing overwrite.") from error


def seed_audit(event, index, digest):
    suffix = hashlib.sha256(f"{digest}:{index}".encode()).hexdigest()
    return dict(event_group="AUDIT", event_key=f"{index + 1:020d}#{suffix}",
                revision=index + 1, event=copy.deepcopy(event), migration_id=digest)


def freeze_source(s3, ddb, table, audit_table):
    key = PREFIX + "job_moderation.json"
    for _ in range(5):
        raw, etag = read_s3(s3, key)
        source = json.loads(raw)
        if source.get("schema_version") == 2:
            if source.get("backend") == "DYNAMODB_MIGRATING":
                migration = source["migration"]
            elif source.get("backend") == "DYNAMODB":
                meta = get_item(ddb, table, {"record_id": META_KEY})
                if not meta or source.get("migration_id") != meta.get("migration_id"):
                    raise RuntimeError("DynamoDB migration metadata missing or mismatched; no fallback to an old backup.")
                migration = dict(id=meta["migration_id"], source_digest=meta["source_digest"], backup_key=meta["source_backup_key"],
                                 table=table, audit_table=meta["audit_table"], started_at=meta["migration_started_at"])
            else:
                raise RuntimeError("Unknown moderation schema 2 backend.")
            if migration["table"] != table or migration["audit_table"] != audit_table:
                raise RuntimeError("Source already targets different DynamoDB tables.")
            original, _ = read_s3(s3, migration["backup_key"])
            if hashlib.sha256(original).hexdigest() != migration["source_digest"]:
                raise RuntimeError("Migration backup checksum mismatch.")
            return validate_control(json.loads(original)), migration
        validate_control(source)
        # Check item size and JSON validity before fencing live writers.
        for value in list(source["deleted_jobs"].values()) + source["audit_log"]:
            if len(json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")) > 300_000:
                raise RuntimeError("A moderation/audit item is too large for DynamoDB migration.")
        digest = hashlib.sha256(raw).hexdigest()
        backup_key = f"control/moderation-backups/phase2-{digest}.json"
        try:
            s3.put_object(Bucket=BUCKET, Key=backup_key, Body=raw, ContentType="application/json",
                          ServerSideEncryption="AES256", IfNoneMatch="*")
        except Exception as error:
            if error_code(error) != "PreconditionFailed":
                raise
            existing, _ = read_s3(s3, backup_key)
            if existing != raw:
                raise RuntimeError("Backup key exists with different bytes.") from error
        migration = dict(id=str(uuid.uuid4()), source_digest=digest, backup_key=backup_key,
                         table=table, audit_table=audit_table, started_at=utc_now())
        fenced = dict(source, schema_version=2, backend="DYNAMODB_MIGRATING", migration=migration)
        try:
            s3.put_object(Bucket=BUCKET, Key=key,
                Body=(json.dumps(fenced, ensure_ascii=False, separators=(",", ":")) + "\n").encode(),
                ContentType="application/json", ServerSideEncryption="AES256", IfMatch=etag)
            print("S3_PHASE2_BACKUP_AND_FENCE_READY", backup_key, flush=True)
            return source, migration
        except Exception as error:
            if error_code(error) not in ("PreconditionFailed", "ConditionalRequestConflict", "412", "409"):
                raise
    raise RuntimeError("Source changed repeatedly during migration; no data overwritten.")


def import_source(client, table, audit_table, source, migration):
    revision = len(source["audit_log"])
    meta = dict(record_id=META_KEY, project=PROJECT, schema_version=1, status="IMPORTING", revision=revision,
        deleted_count=len(source["deleted_jobs"]), audit_count=revision, audit_table=audit_table,
        migration_id=migration["id"], source_digest=migration["source_digest"], source_backup_key=migration["backup_key"],
        migration_started_at=migration["started_at"], projection_bucket=BUCKET, projection_prefix=PREFIX)
    existing = get_item(client, table, {"record_id": META_KEY})
    if existing:
        if existing.get("migration_id") != meta["migration_id"] or existing.get("source_digest") != meta["source_digest"]:
            raise RuntimeError("DynamoDB metadata belongs to another migration; refusing overwrite.")
        if existing["status"] == "READY":
            print("DYNAMODB_IMPORT_ALREADY_READY", flush=True)
            return
    else:
        put_once(client, table, meta)
    for job_id, record in source["deleted_jobs"].items():
        item = dict(record_id="JOB#" + job_id, version=revision, is_deleted=True, payload=record)
        put_once(client, table, item)
        if get_item(client, table, {"record_id": item["record_id"]}) != item:
            raise RuntimeError("Imported job verification failed.")
    for index, event in enumerate(source["audit_log"]):
        item = seed_audit(event, index, migration["source_digest"])
        put_once(client, audit_table, item)
        if get_item(client, audit_table, {"event_group": "AUDIT", "event_key": item["event_key"]}) != item:
            raise RuntimeError("Imported audit verification failed.")
    client.update_item(TableName=table, Key=encode_item({"record_id": META_KEY}),
        UpdateExpression="SET #status = :ready",
        ConditionExpression="#status = :importing AND migration_id = :migration",
        ExpressionAttributeNames={"#status": "status"},
        ExpressionAttributeValues=encode_item({":ready": "READY", ":importing": "IMPORTING", ":migration": migration["id"]}))
    print("DYNAMODB_IMPORT_VERIFIED", "deleted", len(source["deleted_jobs"]), "audit", len(source["audit_log"]), flush=True)


def verify_owned(glue, name, sql, table=False, legacy_file=None):
    try:
        existing = glue.get_table(DatabaseName=DATABASE, Name=name)["Table"]
    except Exception as error:
        if error_code(error) == "EntityNotFoundException":
            return
        raise
    parameters = existing.get("Parameters", {})
    if legacy_file and parameters.get("moderation_owner") == "vn-it-job-market-phase2":
        old = (ROOT / "sql" / legacy_file).read_text(encoding="utf-8-sig")
        verify_existing_table(glue, name, old, BUCKET, PREFIX)
        return
    if parameters.get("moderation_owner") != OWNER:
        raise RuntimeError(f"Existing object {name} has a different owner.")
    if table:
        descriptor = existing.get("StorageDescriptor", {})
        if (descriptor.get("Location", "").rstrip("/") != f"s3://{BUCKET}/{PREFIX}".rstrip("/")
                or descriptor.get("SerdeInfo", {}).get("SerializationLibrary") != "org.apache.hive.hcatalog.data.JsonSerDe"):
            raise RuntimeError("Existing v3 control table has different storage.")
    else:
        encoded = existing["ViewOriginalText"].removeprefix("/* Presto View: ").removesuffix(" */")
        rendered = json.loads(base64.b64decode(encoded))["originalSql"]
        if (parameters.get("moderation_sql_sha256") != sql_fingerprint(sql)
                or parameters.get("moderation_rendered_sha256") != sql_fingerprint(rendered)):
            raise RuntimeError(f"Existing view {name} changed; refusing overwrite.")


def provision_views(glue, athena):
    for name, filename in SQL_FILES:
        sql = (ROOT / "sql" / filename).read_text(encoding="utf-8-sig").replace("{{BUCKET}}", BUCKET).replace("{{PREFIX}}", PREFIX)
        verify_owned(glue, name, sql, table=name.endswith("control_v3"))
        execute_athena(athena, sql, BUCKET)
        if not name.endswith("control_v3"):
            mark_view_owned(glue, name, sql, OWNER)
        print("ATHENA_V3_READY", name, flush=True)


def activate_aliases(glue, athena):
    for name, filename, legacy in ALIASES:
        sql = (ROOT / "sql" / filename).read_text(encoding="utf-8-sig")
        verify_owned(glue, name, sql, legacy_file=legacy)
        execute_athena(athena, sql, BUCKET)
        mark_view_owned(glue, name, sql, OWNER)
        print("ATHENA_COMPAT_ALIAS_READY", name, flush=True)


def activate_config(table, audit_table):
    path = ROOT / ".streamlit" / "secrets.toml"
    text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    backup = path.with_name("secrets.toml.phase3.bak")
    if path.exists() and not backup.exists():
        with backup.open("x", encoding="utf-8") as output:
            output.write(text)
    section = (f'[moderation]\nbackend = "dynamodb"\ns3_bucket = "{BUCKET}"\ns3_prefix = "{PREFIX}"\n'
               f'dynamodb_table = "{table}"\naudit_table = "{audit_table}"\nregion = "ap-southeast-1"\n')
    pattern = r"(?ms)^\[moderation\][^\n]*\n.*?(?=^\[|\Z)"
    text = re.sub(pattern, lambda match: section + "\n", text) if re.search(pattern, text) else text.rstrip() + "\n\n" + section
    tomllib.loads(text)
    atomic_text(path, text)


def verify_runtime(store, athena):
    for _ in range(3):
        store.sync_projection()
        snapshot = store.snapshot()
        def count(sql):
            return int(execute_athena(athena, sql, BUCKET)[0]["n"])
        projection = execute_athena(athena, "SELECT revision FROM vn_it_job_market.itviec_moderation_control_v3 WHERE schema_version=2 AND backend='DYNAMODB'", BUCKET)
        deleted = count("SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_deleted_jobs")
        source = count("SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_current_jobs WHERE status='ACTIVE'")
        active = count("SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_active_jobs")
        leaks = count("SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_active_jobs j INNER JOIN vn_it_job_market.itviec_deleted_jobs d ON j.job_id=d.job_id")
        count("SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_active_job_skills")
        if store.metadata()["revision"] != snapshot["revision"]:
            continue
        if len(projection) != 1 or int(projection[0]["revision"]) != snapshot["revision"] or deleted != len(snapshot["deleted_jobs"]) or leaks:
            raise RuntimeError("DynamoDB/S3/Athena verification mismatch; not activating.")
        print("PHASE3_VERIFIED", json.dumps(dict(revision=snapshot["revision"], audit_count=snapshot["audit_count"], deleted=deleted,
              source_active=source, public_active=active, leaked=leaks)), flush=True)
        return
    raise RuntimeError("Moderation kept changing during verification; retry deployment.")


def deploy(table=STATE_TABLE, audit_table=AUDIT_TABLE):
    import boto3
    session = boto3.Session(region_name="ap-southeast-1")
    ddb, s3, glue, athena = (session.client(name) for name in ("dynamodb", "s3", "glue", "athena"))
    provision_table(ddb, table)
    provision_table(ddb, audit_table, audit=True)
    provision_views(glue, athena)
    for name, filename, legacy in ALIASES:
        verify_owned(glue, name, (ROOT / "sql" / filename).read_text(encoding="utf-8-sig"), legacy_file=legacy)
    source, migration = freeze_source(s3, ddb, table, audit_table)
    import_source(ddb, table, audit_table, source, migration)
    store = DynamoModerationStore(ddb, s3, table, audit_table)
    store.sync_projection()
    activate_aliases(glue, athena)
    verify_runtime(store, athena)
    marker = dict(table=table, audit_table=audit_table, migration_id=migration["id"], activated_at=utc_now())
    atomic_text(DEFAULT_PATH.with_name("moderation_dynamodb_active.json"), json.dumps(marker, indent=2))
    activate_config(table, audit_table)
    print("PHASE3_ACTIVATED: DynamoDB state + audit, S3/Athena projection; source and user data unchanged", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.parse_args()
    deploy()
