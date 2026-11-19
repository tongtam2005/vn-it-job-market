"""Explicit, backed-up download of one published AWS run. Never writes AWS."""
import hashlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import boto3
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
BUCKET = "vn-it-job-market-data-381924757765-ap-southeast-1-an"
CANONICAL = "analytics/itviec/current_jobs.parquet"


def main():
    client = boto3.client("s3", region_name="ap-southeast-1")
    head = client.head_object(Bucket=BUCKET, Key=CANONICAL)
    run = head.get("Metadata", {}).get("run-id", "")
    if not run or "/" in run or ".." in run:
        raise ValueError("Canonical dataset has no valid run identifier")
    prefix = f"pipeline-runs/{run}/data/runs/{run}/staged/"

    def read(key, **kwargs):
        response = client.get_object(Bucket=BUCKET, Key=key, **kwargs)
        try:
            return response["Body"].read()
        finally:
            response["Body"].close()

    files = {"data/current/itviec/current_jobs.json": read(prefix + "current/itviec/current_jobs.json"),
             "data/clean/itviec/current_jobs_clean.json": read(prefix + "clean/itviec/current_jobs_clean.json"),
             "data/analytics/itviec/current_jobs.parquet": read(CANONICAL, IfMatch=head["ETag"])}
    parquet = pq.read_table(io.BytesIO(files["data/analytics/itviec/current_jobs.parquet"]))
    ids = parquet.column("job_id").to_pylist()
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Canonical dataset is empty or contains duplicate IDs")
    for name, content in files.items():
        if name.endswith(".json"):
            jobs = json.loads(content)["jobs"]
            if len(jobs) != len(ids) or {job["job_id"] for job in jobs} != set(ids):
                raise ValueError("Published artifacts do not agree")
    digest = hashlib.sha256(files["data/analytics/itviec/current_jobs.parquet"]).hexdigest()
    if head.get("Metadata", {}).get("sha256") not in (None, digest):
        raise ValueError("Canonical checksum does not match metadata")
    if client.head_object(Bucket=BUCKET, Key=CANONICAL)["ETag"] != head["ETag"]:
        raise ValueError("A new dataset was published during download; retry later")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8]
    backup = ROOT / "data/backups/local-sync" / stamp
    backup.mkdir(parents=True)
    # Back up every original before replacing the first target. No deletes.
    for name in files:
        target = ROOT / name
        if target.exists():
            saved = backup / name
            saved.parent.mkdir(parents=True, exist_ok=True)
            saved.write_bytes(target.read_bytes())
    manifest = {"run_id": run, "downloaded_at": datetime.now(timezone.utc).isoformat(),
                "s3_last_modified": head["LastModified"].isoformat(), "row_count": len(ids),
                "sha256": {name: hashlib.sha256(content).hexdigest() for name, content in files.items()}}
    (backup / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    for name, content in files.items():
        target = ROOT / name
        target.parent.mkdir(parents=True, exist_ok=True)
        pending = target.with_name(target.name + ".sync-pending")
        pending.write_bytes(content)
        pending.replace(target)
    print("LOCAL_SYNC_OK", len(ids), "RUN", run)
    print("BACKUP", backup)


if __name__ == "__main__":
    main()
