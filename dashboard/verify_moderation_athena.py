"""Verify nonempty Hive JSON moderation parsing using owned temporary AWS resources."""
from pathlib import Path
import uuid

from athena_admin import execute_athena, DATABASE
from s3_moderation_store import initialize_shared_control, error_code
from s3_store import BUCKET


def verify_nonempty_json():
    import boto3
    session = boto3.Session(region_name="ap-southeast-1")
    s3, glue, athena = (session.client(service) for service in ("s3", "glue", "athena"))
    token = uuid.uuid4().hex
    name = "itviec_moderation_check_" + token
    prefix = f"control/moderation-verification/{token}/"
    key = prefix + "job_moderation.json"
    location = f"s3://{BUCKET}/{prefix}"
    try:
        glue.get_table(DatabaseName=DATABASE, Name=name)
    except Exception as error:
        if error_code(error) != "EntityNotFoundException":
            raise
    else:
        raise RuntimeError("Temporary table unexpectedly exists; no overwrite allowed.")
    sample = {
        "schema_version": 1,
        "deleted_jobs": {"phase2_synthetic_job": dict(job_id="phase2_synthetic_job", title="Kiểm tra JSON", company="Synthetic",
            location="Hồ Chí Minh", status="DELETED", is_deleted=True, previous_status="ACTIVE",
            deleted_at="2026-10-27T10:00:00+07:00", deleted_by="deployment-verification", reason="Manual moderation",
            details="line 1\nline 2")},
        "audit_log": [dict(event_id=token, action="DELETE_JOB", job_id="phase2_synthetic_job")],
    }
    created_object, created_table = False, False
    try:
        initialize_shared_control(s3, BUCKET, prefix, sample)
        created_object = True
        sql = (Path(__file__).resolve().parents[1] / "sql" / "create_itviec_moderation_table.sql").read_text(encoding="utf-8-sig")
        sql = sql.replace("itviec_moderation_control", name).replace("{{BUCKET}}", BUCKET).replace("{{PREFIX}}", prefix)
        execute_athena(athena, sql, BUCKET)
        created_table = True
        rows = execute_athena(athena, f"""SELECT job_key AS job_id, entry.title AS title,
            entry.is_deleted AS is_deleted, entry.reason AS reason, entry.details AS details
            FROM {DATABASE}.{name} CROSS JOIN UNNEST(deleted_jobs) AS t(job_key, entry)""", BUCKET)
        if len(rows) != 1 or rows[0]["job_id"] != "phase2_synthetic_job" or rows[0]["is_deleted"] != "true":
            raise RuntimeError("Athena failed to parse a nonempty moderation record.")
        if rows[0]["title"] != "Kiểm tra JSON" or rows[0]["details"] != "line 1\nline 2":
            raise RuntimeError("Athena JSON Unicode/newline fields were not preserved.")
        print("NONEMPTY_HIVE_JSON_OK: map, struct, boolean, Unicode and escaped newline")
    finally:
        if created_table:
            table = glue.get_table(DatabaseName=DATABASE, Name=name)["Table"]
            if table.get("StorageDescriptor", {}).get("Location", "").rstrip("/") != location.rstrip("/"):
                raise RuntimeError("Temporary table location changed; refusing cleanup.")
            execute_athena(athena, f"DROP TABLE {DATABASE}.{name}", BUCKET)
        if created_object:
            # Exact key created for this verification, never the real moderation control or job datasets.
            s3.delete_object(Bucket=BUCKET, Key=key)
        print("OWNED_TEMP_RESOURCES_CLEANED")


if __name__ == "__main__":
    verify_nonempty_json()
