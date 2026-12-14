"""Automatically purge EXPIRED jobs that have exceeded the 6-month (180-day) retention period."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from uuid import uuid4
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "processors") not in sys.path:
    sys.path.insert(0, str(ROOT / "processors"))

import pipeline_state
from run_pipeline import acquire_pipeline_lock, checkpoint, execute_output, read
from sync_itviec_current import (
    RETENTION_DAYS,
    create_expired_event,
    retention_exceeded,
    save_history,
)

VIETNAM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _prune_hidden_registry(purged_ids, active_ids, bucket, region, client=None):
    """Remove permanently purged or reopened job IDs from the hidden-expired registry."""
    remove_ids = set(purged_ids) | set(active_ids)
    if not remove_ids:
        return
    local_hidden = ROOT / "data/control/expired_hidden.json"
    if local_hidden.exists():
        try:
            doc = json.loads(local_hidden.read_text(encoding="utf-8-sig"))
            hidden = doc.get("hidden_jobs", {})
            changed = False
            for jid in list(hidden):
                if jid in remove_ids:
                    hidden.pop(jid, None)
                    changed = True
            if changed:
                doc["updated_at"] = datetime.now(VIETNAM_TZ).isoformat(timespec="seconds")
                pipeline_state.write_json(local_hidden, doc)
        except (OSError, ValueError):
            pass

    if client and bucket:
        s3_key = "control/moderation/expired_hidden.json"
        try:
            res = client.get_object(Bucket=bucket, Key=s3_key)
            doc = json.loads(res["Body"].read())
            hidden = doc.get("hidden_jobs", {})
            if any(jid in hidden for jid in remove_ids):
                for jid in remove_ids:
                    hidden.pop(jid, None)
                doc["updated_at"] = datetime.now(VIETNAM_TZ).isoformat(timespec="seconds")
                client.put_object(
                    Bucket=bucket,
                    Key=s3_key,
                    Body=json.dumps(doc, ensure_ascii=False, indent=2).encode("utf-8"),
                    ContentType="application/json",
                    ServerSideEncryption="AES256",
                )
        except Exception:
            pass


def run_retention_purge(retention_days=None, publish=None):
    os.chdir(ROOT)
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")

    days = RETENTION_DAYS if retention_days is None else max(0, int(retention_days))
    if publish is None:
        publish = os.environ.get("PIPELINE_PUBLISH", "true").lower() == "true"

    control = ROOT / "data/control"
    control.mkdir(parents=True, exist_ok=True)
    check_file = control / "last_retention_check.json"

    with acquire_pipeline_lock(control / "pipeline.lock"):
        current_path = ROOT / "data/current/itviec/current_jobs.json"
        now_vn = datetime.now(VIETNAM_TZ)
        today_vn = now_vn.date().isoformat()
        if not current_path.exists():
            summary = {
                "checked_day": today_vn,
                "checked_at": now_vn.isoformat(timespec="seconds"),
                "retention_days": days,
                "purged_count": 0,
                "expired_remaining": 0,
            }
            pipeline_state.write_json(check_file, summary)
            return summary

        current_doc = read(current_path)
        all_jobs = current_doc.get("jobs", [])
        purged_jobs = [j for j in all_jobs if retention_exceeded(j, now_vn, days)]
        kept_jobs = [j for j in all_jobs if not retention_exceeded(j, now_vn, days)]

        if not purged_jobs:
            expired_remaining = sum(1 for j in kept_jobs if j.get("status") == "EXPIRED")
            summary = {
                "checked_day": today_vn,
                "checked_at": now_vn.isoformat(timespec="seconds"),
                "retention_days": days,
                "purged_count": 0,
                "expired_remaining": expired_remaining,
            }
            pipeline_state.write_json(check_file, summary)
            return summary

        if not kept_jobs:
            raise ValueError("Refusing to purge all jobs leaving an empty dataset")

        run_id = "retention-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8]
        run_dir = ROOT / "data/runs" / run_id
        run_dir.mkdir(parents=True)
        status = {
            "run_id": run_id,
            "pid": os.getpid(),
            "mode": f"RETENTION_{days}D",
            "status": "RUNNING",
            "started_at": datetime.now(timezone.utc).isoformat(),
            "day": today_vn,
        }
        checkpoint(run_dir, status, stage="PREFLIGHT")

        region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "ap-southeast-1"
        bucket = os.environ.get("PIPELINE_BUCKET", "vn-it-job-market-data-381924757765-ap-southeast-1-an")
        parquet_key = os.environ.get("PIPELINE_PARQUET_KEY", "analytics/itviec/current_jobs.parquet")
        clean_key = os.environ.get("PIPELINE_CLEAN_KEY", "clean/itviec/current_jobs_clean.json")
        client = None
        old_etag = None

        try:
            if publish:
                import boto3
                client = boto3.client("s3", region_name=region)
                old_etag = client.head_object(Bucket=bucket, Key=parquet_key)["ETag"]
                keys = [
                    o["Key"]
                    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix="analytics/itviec/")
                    for o in page.get("Contents", [])
                    if o["Key"].endswith(".parquet")
                ]
                if keys != [parquet_key]:
                    raise ValueError("Athena prefix must contain exactly the verified canonical Parquet object")

            pipeline_state.recover(ROOT, client)

            staging = run_dir / "staged"
            staged_current = staging / "current/itviec/current_jobs.json"
            staged_current.parent.mkdir(parents=True, exist_ok=True)

            processed_at = now_vn.isoformat(timespec="seconds")
            sorted_kept = sorted(kept_jobs, key=lambda item: item.get("job_id", ""))
            staged_current.write_text(
                json.dumps(
                    {
                        "source": current_doc.get("source", "ITVIEC"),
                        "updated_at": processed_at,
                        "job_count": len(sorted_kept),
                        "jobs": sorted_kept,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            import sync_itviec_current as sync_mod
            old_hist_dir = sync_mod.HISTORY_DIR
            sync_mod.HISTORY_DIR = staging / "history/itviec"
            try:
                events = []
                for job in purged_jobs:
                    ev = create_expired_event(job, processed_at)
                    ev["event_type"] = "PURGED_EXPIRED"
                    ev["reason"] = f"EXPIRED_RETENTION_{days}D_EXCEEDED"
                    events.append(ev)
                hist_file = save_history(
                    events,
                    {
                        "snapshot_complete": False,
                        "incoming_count": 0,
                        "new_count": 0,
                        "updated_count": 0,
                        "unchanged_count": len(sorted_kept),
                        "expired_count": 0,
                        "purged_count": len(purged_jobs),
                        "current_count": len(sorted_kept),
                    },
                    processed_at,
                )
            finally:
                sync_mod.HISTORY_DIR = old_hist_dir

            os.environ["PIPELINE_DATA_ROOT"] = str(staging.resolve())
            checkpoint(run_dir, status, stage="CLEAN")
            clean_staged = staging / "clean/itviec/current_jobs_clean.json"
            execute_output("processors/clean_itviec.py", clean_staged)
            clean_doc = read(clean_staged)
            if len(clean_doc.get("jobs", [])) != len(sorted_kept):
                raise ValueError("Clean output count mismatch after retention purge")

            checkpoint(run_dir, status, stage="PARQUET")
            parquet_staged = staging / "analytics/itviec/current_jobs.parquet"
            execute_output("processors/export_itviec_parquet.py", parquet_staged)
            import pyarrow.parquet as pq
            if pq.read_metadata(parquet_staged).num_rows != len(sorted_kept):
                raise ValueError("Parquet row count mismatch after retention purge")

            artifacts = [staged_current, hist_file, clean_staged, parquet_staged]
            if publish:
                checkpoint(run_dir, status, stage="PUBLISH")
                for path in artifacts:
                    key = f"pipeline-runs/{run_id}/{path.relative_to(ROOT).as_posix()}"
                    client.put_object(
                        Bucket=bucket,
                        Key=key,
                        Body=path.read_bytes(),
                        ServerSideEncryption="AES256",
                        IfNoneMatch="*",
                    )
                journal = pipeline_state.prepare(ROOT, staging, run_id, True, bucket, parquet_key, old_etag)
                client.put_object(
                    Bucket=bucket,
                    Key=parquet_key,
                    Body=parquet_staged.read_bytes(),
                    Metadata={"sha256": journal["sha256"], "run-id": run_id},
                    ServerSideEncryption="AES256",
                    IfMatch=old_etag,
                )
                if clean_key:
                    try:
                        client.put_object(
                            Bucket=bucket,
                            Key=clean_key,
                            Body=clean_staged.read_bytes(),
                            ContentType="application/json",
                            ServerSideEncryption="AES256",
                        )
                    except Exception:
                        pass
            else:
                pipeline_state.prepare(ROOT, staging, run_id, False)

            checkpoint(run_dir, status, stage="COMMIT_LOCAL")
            pipeline_state.recover(ROOT, client)

            purged_ids = [j.get("job_id") for j in purged_jobs if j.get("job_id")]
            active_ids = [j.get("job_id") for j in sorted_kept if j.get("status") == "ACTIVE" and j.get("job_id")]
            _prune_hidden_registry(purged_ids, active_ids, bucket, region, client)

            expired_remaining = sum(1 for j in sorted_kept if j.get("status") == "EXPIRED")
            active_remaining = sum(1 for j in sorted_kept if j.get("status") == "ACTIVE")
            status.update(
                status="SUCCEEDED",
                crawled=0,
                current=len(sorted_kept),
                active_current=active_remaining,
                purged_count=len(purged_jobs),
                published=publish,
            )
            summary = {
                "checked_day": today_vn,
                "checked_at": now_vn.isoformat(timespec="seconds"),
                "retention_days": days,
                "purged_count": len(purged_jobs),
                "expired_remaining": expired_remaining,
                "last_purge_run_id": run_id,
            }
            pipeline_state.write_json(check_file, summary)
            return summary
        except Exception as error:
            status.update(status="FAILED", error_type=type(error).__name__, failed_stage=status.get("stage"))
            raise
        finally:
            os.environ.pop("PIPELINE_DATA_ROOT", None)
            status["finished_at"] = datetime.now(timezone.utc).isoformat()
            checkpoint(run_dir, status, stage="FINISHED")
            print(json.dumps(status), flush=True)


if __name__ == "__main__":
    days_arg = int(sys.argv[1]) if len(sys.argv) > 1 else None
    result = run_retention_purge(retention_days=days_arg)
    print(json.dumps(result, ensure_ascii=False), flush=True)
