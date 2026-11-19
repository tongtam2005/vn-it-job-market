"""Redo journal for local promotion after the canonical S3 commit."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    tmp.replace(path)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def prepare(root, staging, run_id, published, bucket="", key="", etag=None):
    root, staging = Path(root), Path(staging)
    files = []
    for source in staging.rglob("*"):
        if not source.is_file():
            continue
        relative = source.relative_to(staging)
        target = root / "data" / relative
        if target.exists():
            backup = staging.parent / "backup" / relative
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, backup)
        files.append({"source": str(source.relative_to(root)), "target": str(target.relative_to(root)),
                      "sha256": digest(source)})
    journal = dict(run_id=run_id, files=files, published=published, bucket=bucket, key=key,
                   old_etag=etag, prepared_at=datetime.now(timezone.utc).isoformat(),
                   sha256=digest(staging / "analytics/itviec/current_jobs.parquet"))
    write_json(root / "data/control/pending_commit.json", journal)
    return journal


def recover(root, client=None):
    root = Path(root).resolve()
    path = root / "data/control/pending_commit.json"
    if not path.exists():
        return False
    journal = json.loads(path.read_text(encoding="utf-8"))
    if journal["published"]:
        if client is None:
            raise RuntimeError("Pending S3 commit requires publication credentials")
        head = client.head_object(Bucket=journal["bucket"], Key=journal["key"])
        if (head.get("Metadata", {}).get("sha256") != journal["sha256"]
                or head.get("Metadata", {}).get("run-id") != journal["run_id"]):
            if head["ETag"] != journal["old_etag"]:
                raise RuntimeError("Concurrent publisher detected; inspect pending commit")
            # No canonical publication occurred: leave staged files as evidence, retry crawl safely.
            path.unlink()
            return False
    # Validate ALL files before making any replacements; replay is idempotent.
    pairs = []
    for item in journal["files"]:
        source, target = [(root / item[k]).resolve() for k in ("source", "target")]
        if not source.is_relative_to(root / "data/runs") or not target.is_relative_to(root / "data"):
            raise ValueError("Invalid journal path")
        if digest(source) != item["sha256"]:
            raise ValueError("Staged checksum mismatch")
        pairs.append((source, target))
    for source, target in pairs:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".promoting")
        shutil.copyfile(source, tmp)
        tmp.replace(target)
    write_json(root / "data/control/last_commit.json", journal)
    status_path = root / "data/runs" / journal["run_id"] / "status.json"
    if status_path.exists():
        status = json.loads(status_path.read_text(encoding="utf-8"))
        for field in ("error_type", "failed_stage", "retryable"):
            status.pop(field, None)
        status.update(status="SUCCEEDED", stage="FINISHED", published=journal["published"],
                      recovered_commit=True, finished_at=journal["prepared_at"])
        write_json(status_path, status)
    path.unlink()
    return True
