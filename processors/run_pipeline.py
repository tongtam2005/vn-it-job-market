"""Noninteractive ETL pipeline runner. No AWS publication unless explicitly enabled.

All batches must succeed before current is merged. Absence from discovery never
expires a job: discovery coverage is not evidence of a complete source snapshot.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import importlib.util
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from urllib.parse import urlsplit
from uuid import uuid4
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
CODE_ROOT = ROOT


@contextmanager
def acquire_pipeline_lock(lock_path):
    """Cross-platform non-blocking file lock (POSIX flock / Windows msvcrt)."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        import msvcrt
        with lock_path.open("a+b") as lock:
            if lock.tell() == 0:
                lock.write(b"0")
                lock.flush()
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise RuntimeError("Another pipeline is running on this host") from exc
            try:
                yield
            finally:
                try:
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
    else:
        import fcntl
        with lock_path.open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError("Another pipeline is running on this host") from exc
            yield


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def validate_discovery(data, partial_pages=0):
    urls = data.get("job_urls", [])
    failed_pages = data.get("failed_pages") or []
    if partial_pages > 0:
        allowed_limit_stop = (
            len(failed_pages) == 1
            and failed_pages[0].get("error") == "PAGE_LIMIT_REACHED"
            and failed_pages[0].get("page") == partial_pages
        )
        coverage_ok = (data.get("coverage_checked") is True and not failed_pages) or allowed_limit_stop
    else:
        coverage_ok = data.get("coverage_checked") is True and not failed_pages
    if (not coverage_ok or not isinstance(urls, list)
            or not urls or not all(isinstance(url, str) for url in urls) or len(urls) != len(set(urls))):
        raise ValueError("Discovery empty, duplicated or has failed pages")
    if any(urlsplit(url).scheme != "https" or urlsplit(url).netloc != "itviec.com"
           or not urlsplit(url).path.startswith("/it-jobs/") or urlsplit(url).query or urlsplit(url).fragment for url in urls):
        raise ValueError("Unexpected discovery URL")
    return urls


def validate_batch(data, number, expected, discovery):
    jobs = data.get("jobs", [])
    ids = [job.get("job_id") for job in jobs]
    valid = (data.get("batch_number") == number
             and data.get("batch_complete") is True
             and data.get("stopped_early") is False
             and data.get("failed_count") == 0
             and data.get("success_count") == expected
             and data.get("expected_count") == expected
             and len(jobs) == expected and all(ids) and len(set(ids)) == expected
             and Path(data.get("discovery_file", "")).resolve() == discovery.resolve())
    if not valid:
        raise ValueError(f"Invalid batch {number}; current and published data unchanged")
    return jobs


def execute(script, *args, extra_env=None):
    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)
    subprocess.run([sys.executable, "-u", str(ROOT / script), *map(str, args)],
                   cwd=ROOT, env=env, check=True, timeout=int(os.environ.get("PIPELINE_STEP_TIMEOUT", "7200")))


def execute_output(script, output):
    before = output.stat().st_mtime_ns if output.exists() else None
    execute(script)
    if not output.exists() or output.stat().st_mtime_ns == before:
        raise ValueError(f"Missing fresh output from {script}")


def new_file(folder, pattern, previous):
    files = set(folder.glob(pattern)) - previous
    if len(files) != 1:
        raise ValueError(f"Expected one NEW output for {pattern}; refusing stale input")
    return files.pop()


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, CODE_ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def checkpoint(run_dir, status, **changes):
    status.update(changes, updated_at=datetime.now(timezone.utc).isoformat())
    temp = run_dir / "status.json.tmp"
    temp.write_text(json.dumps(status, indent=2), encoding="utf-8")
    temp.replace(run_dir / "status.json")


def main():
    os.chdir(ROOT)
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    control = ROOT / "data/control"
    control.mkdir(parents=True, exist_ok=True)
    active_file = control / "active_pipeline.json"
    with acquire_pipeline_lock(control / "pipeline.lock"):
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8]
        run_dir = ROOT / "data/runs" / run_id
        run_dir.mkdir(parents=True)
        partial_pages = max(0, int(os.environ.get("PIPELINE_PARTIAL_PAGES", "0") or "0"))
        force = os.environ.get("PIPELINE_FORCE", "false").lower() == "true" or "--force" in sys.argv[1:]
        fresh_discovery = os.environ.get("PIPELINE_FRESH_DISCOVERY", "false").lower() == "true"
        mode = f"TOP_{partial_pages}_PAGES" if partial_pages > 0 else "FULL"
        started_at = datetime.now(timezone.utc).isoformat()
        status = {
            "run_id": run_id,
            "pid": os.getpid(),
            "mode": mode,
            "partial_pages": partial_pages,
            "status": "RUNNING",
            "started_at": started_at,
        }
        active_file.write_text(json.dumps({
            "run_id": run_id,
            "pid": os.getpid(),
            "mode": mode,
            "started_at": started_at,
        }, indent=2), encoding="utf-8")
        checkpoint(run_dir, status, stage="PREFLIGHT")
        pipeline_state = load_module("pipeline_state", "processors/pipeline_state.py")
        client = None
        region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "ap-southeast-1"
        bucket = os.environ.get("PIPELINE_BUCKET", "")
        publish = os.environ.get("PIPELINE_PUBLISH", "false").lower() == "true"
        try:
            parquet_key = os.environ.get("PIPELINE_PARQUET_KEY", "")
            clean_key = os.environ.get("PIPELINE_CLEAN_KEY", "clean/itviec/current_jobs_clean.json")
            old_etag = None
            if publish:
                if not bucket or not parquet_key.startswith("analytics/itviec/") or not parquet_key.endswith(".parquet"):
                    raise ValueError("Verify PIPELINE_BUCKET and existing PIPELINE_PARQUET_KEY first")
                current_path = ROOT / "data/current/itviec/current_jobs.json"
                if not current_path.exists() or not read(current_path).get("jobs"):
                    raise ValueError("Seed verified current_jobs.json from the existing pipeline before publication")
                import boto3
                client = boto3.client("s3", region_name=region)
                # Existing canonical key is required. CAS prevents concurrent publishers overwriting it.
                old_etag = client.head_object(Bucket=bucket, Key=parquet_key)["ETag"]
                keys = [o["Key"] for page in client.get_paginator("list_objects_v2").paginate(
                    Bucket=bucket, Prefix="analytics/itviec/") for o in page.get("Contents", [])
                    if o["Key"].endswith(".parquet")]
                if keys != [parquet_key]:
                    raise ValueError("Athena prefix must contain exactly the verified canonical Parquet object")
            pipeline_state.recover(ROOT, client)
            day = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date().isoformat()
            status["day"] = day
            prior = [read(p) for p in sorted((ROOT / "data/runs").glob("*/status.json")) if p.parent != run_dir]
            if not force and any(r.get("day") == day and r.get("status") == "SUCCEEDED" and r.get("published") == publish for r in prior):
                status.update(status="SKIPPED", reason="ALREADY_COMPLETED_TODAY")
                return
            raw = ROOT / "data/raw/itviec"
            raw.mkdir(parents=True, exist_ok=True)
            previous = set(raw.glob("itviec_urls_*.json"))
            checkpoint(run_dir, status, stage="DISCOVERY")
            reusable = []
            if not fresh_discovery and partial_pages == 0:
                for path in previous:
                    age = time.time() - path.stat().st_mtime
                    document = read(path)
                    if (0 <= age <= 21600 and document.get("coverage_checked") is True
                            and str(document.get("discovery_time", ""))[:10] == day
                            and not document.get("failed_pages")):
                        reusable.append(path)
            if reusable:
                discovery = max(reusable, key=lambda p: p.stat().st_mtime)
            else:
                extra_env = {"CRAWL_MAX_PAGES": str(partial_pages)} if partial_pages > 0 else None
                execute("collectors/discover_itviec_jobs.py", extra_env=extra_env)
                discovery = new_file(raw, "itviec_urls_*.json", previous)
            discovered = read(discovery)
            errors = [
                str(item.get("error", ""))
                for item in discovered.get("failed_pages", [])
                if not (partial_pages > 0 and item.get("error") == "PAGE_LIMIT_REACHED")
            ]
            status["retryable"] = bool(errors) and all(e == "TIMEOUT" or e.startswith("REQUEST_ERROR") or e in ("HTTP_500", "HTTP_502", "HTTP_503", "HTTP_504") for e in errors)
            urls = validate_discovery(discovered, partial_pages=partial_pages)
            if partial_pages == 0:
                successful_counts = [
                    r.get("crawled", 0) for r in prior
                    if r.get("status") == "SUCCEEDED" and r.get("mode", "FULL") == "FULL"
                ]
                baseline = max(successful_counts[-7:], default=0)
                if baseline and len(urls) < baseline * 0.6:
                    raise ValueError("Discovery fell below 60 percent of recent successful coverage; inspect source")
            os.environ["PIPELINE_DISCOVERY_FILE"] = str(discovery.resolve())
            batch_dir = raw / "batches"
            batch_dir.mkdir(exist_ok=True)
            jobs, artifacts = [], [discovery]
            total_batches = math.ceil(len(urls) / 25)
            checkpoint(run_dir, status, stage="CRAWL", discovered_urls=len(urls), total_batches=total_batches, completed_batches=0)
            for number in range(1, total_batches + 1):
                pattern = f"itviec_batch_{number:03d}_*.json"
                previous = set(batch_dir.glob(pattern))
                execute("collectors/itviec_batch_collector.py", number)
                batch = new_file(batch_dir, pattern, previous)
                batch_data = read(batch)
                errors = [str(item.get("error", "")) for item in batch_data.get("failed_urls", [])]
                status["retryable"] = bool(errors) and all(e == "TIMEOUT" or e.startswith("REQUEST_ERROR") or e in ("HTTP_500", "HTTP_502", "HTTP_503", "HTTP_504") for e in errors)
                jobs.extend(validate_batch(batch_data, number, min(25, len(urls) - (number - 1) * 25), discovery))
                artifacts.append(batch)
                checkpoint(run_dir, status, completed_batches=number, crawled=len(jobs))
                if number < total_batches:
                    time.sleep(15)
            ids = [job["job_id"] for job in jobs]
            if len(ids) != len(set(ids)):
                raise ValueError("Duplicate job_id across batches")
            is_full_snapshot = (partial_pages == 0 and discovered.get("coverage_checked") is True)
            aggregate = run_dir / "validated_snapshot.json"
            aggregate.write_text(json.dumps({"jobs": jobs, "snapshot_complete": is_full_snapshot}, ensure_ascii=False), encoding="utf-8")
            staging = run_dir / "staged"
            seed = staging / "current/itviec/current_jobs.json"
            seed.parent.mkdir(parents=True, exist_ok=True)
            original = ROOT / "data/current/itviec/current_jobs.json"
            if original.exists():
                shutil.copy2(original, seed)
            sync = load_module("sync_current", "processors/sync_itviec_current.py")
            sync.CURRENT_DIR, sync.CURRENT_FILE = seed.parent, seed
            sync.HISTORY_DIR = staging / "history/itviec"
            os.environ["PIPELINE_DATA_ROOT"] = str(staging.resolve())
            checkpoint(run_dir, status, stage="SYNC_CURRENT")
            # Feed only this run's validated aggregate, never an arbitrary latest batch.
            sync.get_latest_batch_file = lambda: aggregate
            history_dir = staging / "history/itviec"
            old_history = set(history_dir.glob("events_*.json"))
            sync.main()
            new_events = sorted(set(history_dir.glob("events_*.json")) - old_history)
            artifacts.extend(new_events)
            sync_summary = {}
            if new_events:
                sync_summary = read(new_events[-1]).get("summary", {})
            checkpoint(run_dir, status, stage="CLEAN")
            clean_staged = staging / "clean/itviec/current_jobs_clean.json"
            execute_output("processors/clean_itviec.py", clean_staged)
            clean = read(clean_staged)
            current = read(seed)
            if not clean.get("jobs") or len(clean["jobs"]) != len(current["jobs"]):
                raise ValueError("Clean output count mismatch")
            checkpoint(run_dir, status, stage="PARQUET")
            parquet = staging / "analytics/itviec/current_jobs.parquet"
            execute_output("processors/export_itviec_parquet.py", parquet)
            import pyarrow.parquet as pq
            if pq.read_metadata(parquet).num_rows != len(clean["jobs"]):
                raise ValueError("Parquet row count mismatch")
            artifacts.extend([aggregate, seed, clean_staged, parquet])
            if publish:
                checkpoint(run_dir, status, stage="PUBLISH")
                # Run artifacts live OUTSIDE the Athena scan prefix. No delete/sync --delete.
                for path in artifacts:
                    key = f"pipeline-runs/{run_id}/{path.relative_to(ROOT).as_posix()}"
                    client.put_object(Bucket=bucket, Key=key, Body=path.read_bytes(),
                                      ServerSideEncryption="AES256", IfNoneMatch="*")
                journal = pipeline_state.prepare(ROOT, staging, run_id, True, bucket, parquet_key, old_etag)
                client.put_object(Bucket=bucket, Key=parquet_key, Body=parquet.read_bytes(),
                                  Metadata={"sha256": journal["sha256"], "run-id": run_id},
                                  ServerSideEncryption="AES256", IfMatch=old_etag)
                if clean_key and clean_key.startswith("clean/itviec/") and clean_key.endswith(".json"):
                    try:
                        client.put_object(Bucket=bucket, Key=clean_key, Body=clean_staged.read_bytes(),
                                          ContentType="application/json", ServerSideEncryption="AES256")
                    except Exception:
                        print("Notice: skipped optional clean JSON S3 upload", file=sys.stderr)
            else:
                pipeline_state.prepare(ROOT, staging, run_id, False)
            checkpoint(run_dir, status, stage="COMMIT_LOCAL")
            pipeline_state.recover(ROOT, client)
            active_jobs = sum(1 for item in current["jobs"] if item.get("status") == "ACTIVE")
            status.update(
                status="SUCCEEDED",
                crawled=len(jobs),
                current=len(current["jobs"]),
                active_current=active_jobs,
                new_count=sync_summary.get("new_count", 0),
                updated_count=sync_summary.get("updated_count", 0),
                unchanged_count=sync_summary.get("unchanged_count", 0),
                expired_count=sync_summary.get("expired_count", 0),
                purged_count=sync_summary.get("purged_count", 0),
                published=publish,
            )
        except Exception as error:
            # Avoid recording exception text that could contain credentials/headers.
            status.update(status="FAILED", error_type=type(error).__name__, failed_stage=status.get("stage"))
            raise
        finally:
            try:
                active_file.unlink(missing_ok=True)
            except OSError:
                pass
            os.environ.pop("PIPELINE_DATA_ROOT", None)
            os.environ.pop("PIPELINE_DISCOVERY_FILE", None)
            status["finished_at"] = datetime.now(timezone.utc).isoformat()
            checkpoint(run_dir, status, stage="FINISHED")
            print(json.dumps(status), flush=True)
            if client:
                try:
                    client.put_object(Bucket=bucket, Key=f"pipeline-runs/{run_id}/status.json",
                                      Body=json.dumps(status).encode(), ServerSideEncryption="AES256")
                except Exception:
                    print("Could not publish run status; see local status.json", file=sys.stderr)


if __name__ == "__main__":
    main()
