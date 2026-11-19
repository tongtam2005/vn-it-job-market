"""Provision Phase 2 control + Athena views, then activate S3 mode without losing local audit."""
import argparse
import base64
from contextlib import nullcontext
from datetime import datetime, timezone
import json
import hashlib
import os
from pathlib import Path
import re
import tempfile
import tomllib

from athena_admin import DATABASE, execute_athena
from moderation_store import ModerationStore, DEFAULT_PATH, MIGRATION_MARKER, validate_control
from s3_moderation_store import S3ModerationStore, initialize_shared_control, error_code
from s3_store import BUCKET

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "control/moderation/"
SQL_FILES = (
    ("itviec_moderation_control", "create_itviec_moderation_table.sql"),
    ("itviec_deleted_jobs", "create_itviec_deleted_jobs_view.sql"),
    ("itviec_active_jobs", "create_itviec_active_jobs_view.sql"),
    ("itviec_active_job_skills", "create_itviec_active_skills_view.sql"),
)


def atomic_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as output:
            name = Path(output.name)
            output.write(text)
            output.flush()
            os.fsync(output.fileno())
        try:
            os.replace(name, path)
        except PermissionError:
            if path.name != "secrets.toml" or not path.exists():
                raise
            # Some Windows file watchers deny replacement but allow writing the file.
            # Back up the existing secrets before this limited config-only fallback.
            backup = path.with_name("secrets.toml.phase2.bak")
            if not backup.exists():
                with backup.open("x", encoding="utf-8") as output:
                    output.write(path.read_text(encoding="utf-8-sig"))
            with path.open("w", encoding="utf-8") as output:
                output.write(text)
                output.flush()
                os.fsync(output.fileno())
    finally:
        if name and name.exists():
            name.unlink()


def activate_config(bucket, prefix):
    path = ROOT / ".streamlit" / "secrets.toml"
    text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    section = ("[moderation]\nbackend = \"s3\"\n"
               f"s3_bucket = {json.dumps(bucket)}\ns3_prefix = {json.dumps(prefix)}\n")
    pattern = r"(?ms)^\[moderation\][^\n]*\n.*?(?=^\[|\Z)"
    if re.search(pattern, text):
        text = re.sub(pattern, lambda match: section + "\n", text)
    else:
        text = text.rstrip() + "\n\n" + section
    tomllib.loads(text)
    atomic_text(path, text)


def normalized_sql(sql):
    # Preserve literal case/spacing. Athena's rendered SQL gets a separate checksum.
    return sql.replace("\r\n", "\n").strip().rstrip(";")


def sql_fingerprint(sql):
    return hashlib.sha256(normalized_sql(sql).encode("utf-8")).hexdigest()


def mark_view_owned(glue, name, sql, owner="vn-it-job-market-phase2"):
    table = glue.get_table(DatabaseName=DATABASE, Name=name)["Table"]
    encoded = table["ViewOriginalText"].removeprefix("/* Presto View: ").removesuffix(" */")
    rendered = json.loads(base64.b64decode(encoded))["originalSql"]
    fields = glue.meta.service_model.operation_model("UpdateTable").input_shape.members["TableInput"].members
    payload = {key: value for key, value in table.items() if key in fields}
    payload["Parameters"] = dict(table.get("Parameters", {}),
        moderation_owner=owner, moderation_sql_sha256=sql_fingerprint(sql),
        moderation_rendered_sha256=sql_fingerprint(rendered))
    glue.update_table(DatabaseName=DATABASE, TableInput=payload)


def verify_existing_table(glue, name, sql, bucket, prefix):
    try:
        table = glue.get_table(DatabaseName=DATABASE, Name=name)["Table"]
    except Exception as error:
        if error_code(error) == "EntityNotFoundException":
            return
        raise
    if name == "itviec_moderation_control":
        descriptor = table.get("StorageDescriptor", {})
        if (descriptor.get("Location", "").rstrip("/") != f"s3://{bucket}/{prefix}".rstrip("/")
                or descriptor.get("SerdeInfo", {}).get("SerializationLibrary") != "org.apache.hive.hcatalog.data.JsonSerDe"
                or table.get("Parameters", {}).get("moderation_owner") != "vn-it-job-market-phase2"):
            raise RuntimeError(f"Table {name} đã tồn tại nhưng không thuộc cấu hình Phase 2 này. Không ghi đè.")
    else:
        parameters = table.get("Parameters", {})
        encoded = table.get("ViewOriginalText", "")
        try:
            token = encoded.removeprefix("/* Presto View: ").removesuffix(" */")
            original = json.loads(base64.b64decode(token))["originalSql"]
        except (ValueError, KeyError, UnicodeError) as error:
            raise RuntimeError(f"View {name} đã tồn tại với định dạng khác. Không ghi đè.") from error
        if (parameters.get("moderation_owner") == "vn-it-job-market-phase2"
                and parameters.get("moderation_sql_sha256") == sql_fingerprint(sql)
                and parameters.get("moderation_rendered_sha256") == sql_fingerprint(original)):
            return
        expected = re.sub(r"(?is)^\s*CREATE\s+(?:OR\s+REPLACE\s+)?VIEW\s+\S+\s+AS\s+", "", sql)
        if normalized_sql(original) != normalized_sql(expected):
            raise RuntimeError(f"View {name} đã tồn tại với SQL khác. Không tự ghi đè.")


def verify_views(athena, bucket, state):
    def count(sql):
        rows = execute_athena(athena, sql, bucket)
        return int(rows[0]["n"])
    control_rows = count("SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_moderation_control WHERE schema_version=1 AND deleted_jobs IS NOT NULL")
    if control_rows != 1:
        raise RuntimeError("Athena không đọc được đúng một control record; chưa kích hoạt.")
    deleted = count("SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_deleted_jobs")
    if deleted != len(state["deleted_jobs"]):
        raise RuntimeError("Deleted view không khớp control S3; chưa kích hoạt.")
    source = count("SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_current_jobs WHERE status='ACTIVE'")
    visible = count("SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_active_jobs")
    hidden = count("""SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_current_jobs j
        WHERE j.status='ACTIVE' AND EXISTS (SELECT 1 FROM vn_it_job_market.itviec_deleted_jobs d WHERE d.job_id=j.job_id)""")
    leaks = count("""SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_active_jobs j
        INNER JOIN vn_it_job_market.itviec_deleted_jobs d ON d.job_id=j.job_id""")
    execute_athena(athena, "SELECT COUNT(*) AS n FROM vn_it_job_market.itviec_active_job_skills", bucket)
    if leaks or source != visible + hidden:
        raise RuntimeError("View active không khớp nguồn/control; chưa kích hoạt.")
    print("VERIFIED", json.dumps(dict(control_rows=control_rows, deleted=deleted, source_active=source, public_active=visible, hidden=hidden, leaked=leaks)))


def deploy(bucket=BUCKET, prefix=PREFIX):
    import boto3
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", bucket) or prefix != PREFIX:
        raise ValueError("Deployment này chỉ hỗ trợ prefix control/moderation/ và tên bucket S3 hợp lệ.")
    session = boto3.Session(region_name="ap-southeast-1")
    s3, athena, glue = (session.client(service) for service in ("s3", "athena", "glue"))
    block = s3.get_public_access_block(Bucket=bucket)["PublicAccessBlockConfiguration"]
    if not all(block.get(key) for key in ("BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets")):
        raise RuntimeError("Bucket cần bật đầy đủ Block Public Access trước khi triển khai.")
    objects = s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix)
    allowed = {prefix, prefix + "job_moderation.json"}
    for page in objects:
        if any(item["Key"] not in allowed for item in page.get("Contents", [])):
            raise RuntimeError("Prefix moderation chứa file khác; dừng để tránh Athena đọc nhầm.")
    previously_migrated = MIGRATION_MARKER.exists()
    if previously_migrated:
        marker = json.loads(MIGRATION_MARKER.read_text(encoding="utf-8"))
        if marker.get("bucket") != bucket or marker.get("prefix") != prefix:
            raise RuntimeError("Máy đã migration sang vùng S3 khác; dừng triển khai.")
    context = nullcontext(None) if previously_migrated else ModerationStore(DEFAULT_PATH).guard()
    with context as local:
        store = S3ModerationStore(client=s3, bucket=bucket, prefix=prefix)
        if previously_migrated:
            state = store.read()  # Never recreate empty state after a previous migration.
        else:
            state = initialize_shared_control(s3, bucket, prefix, validate_control(local))
        print("S3_CONTROL_READY", f"s3://{bucket}/{store.key}", "deleted", len(state["deleted_jobs"]), "audit", len(state["audit_log"]))
        for name, filename in SQL_FILES:
            sql = (ROOT / "sql" / filename).read_text(encoding="utf-8-sig").replace("{{BUCKET}}", bucket).replace("{{PREFIX}}", prefix)
            verify_existing_table(glue, name, sql, bucket, prefix)
            execute_athena(athena, sql, bucket)
            if name != "itviec_moderation_control":
                mark_view_owned(glue, name, sql)
            print("ATHENA_READY", name)
        verify_views(athena, bucket, store.read())
        marker = dict(bucket=bucket, prefix=prefix, migrated_at=datetime.now(timezone.utc).isoformat())
        atomic_text(MIGRATION_MARKER, json.dumps(marker, ensure_ascii=False, indent=2))
        activate_config(bucket, prefix)
    print("PHASE2_ACTIVATED: S3 control + Athena active views; raw/history/parquet unchanged")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket", default=BUCKET)
    args = parser.parse_args()
    deploy(bucket=args.bucket)
