"""ADMIN-only manual crawl & ETL pipeline controller for localhost / dashboard."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from storage.storage_s3_json_store import BUCKET

ROOT = Path(__file__).resolve().parents[2]
CONTROL_DIR = ROOT / "data/control"
RUNS_DIR = ROOT / "data/runs"
LOCK_FILE = CONTROL_DIR / "pipeline.lock"
ACTIVE_FILE = CONTROL_DIR / "active_pipeline.json"
LOG_FILE = CONTROL_DIR / "latest_pipeline.log"

AWS_REGION = "ap-southeast-1"
PARQUET_KEY = "analytics/itviec/current_jobs.parquet"
CLEAN_KEY = "clean/itviec/current_jobs_clean.json"


def get_python_executable():
    candidates = (
        [ROOT / ".venv/Scripts/python.exe"]
        if os.name == "nt"
        else [ROOT / ".venv/bin/python"]
    )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return Path(sys.executable)


def is_pipeline_locked():
    """Probe the OS file lock without holding it."""
    if not LOCK_FILE.exists():
        return False
    if os.name == "nt":
        import msvcrt
        try:
            with LOCK_FILE.open("r+b") as lock:
                if LOCK_FILE.stat().st_size == 0:
                    return False
                lock.seek(0)
                try:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError:
                    return True
                try:
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
                return False
        except OSError:
            return False
    else:
        import fcntl
        try:
            with LOCK_FILE.open("a") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    return True
                try:
                    fcntl.flock(lock, fcntl.LOCK_UN)
                except OSError:
                    pass
                return False
        except OSError:
            return False


def _read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def _write_status(run_id, status_data):
    run_dir = RUNS_DIR / run_id
    if not run_dir.exists():
        return
    temp = run_dir / "status.json.tmp"
    temp.write_text(json.dumps(status_data, indent=2), encoding="utf-8")
    temp.replace(run_dir / "status.json")


def get_pipeline_state():
    """Return live running status + latest run metadata."""
    running = is_pipeline_locked()
    active_meta = _read_json(ACTIVE_FILE) if ACTIVE_FILE.exists() else None
    latest_status = None

    if active_meta and active_meta.get("run_id"):
        latest_status = _read_json(RUNS_DIR / active_meta["run_id"] / "status.json")

    if latest_status is None and RUNS_DIR.exists():
        status_files = sorted(RUNS_DIR.glob("*/status.json"), reverse=True)
        for path in status_files:
            doc = _read_json(path)
            if isinstance(doc, dict):
                latest_status = doc
                break

    # Clean up stale RUNNING state if the process already exited unexpectedly.
    if not running and isinstance(latest_status, dict) and latest_status.get("status") == "RUNNING":
        latest_status = dict(latest_status)
        latest_status.update(
            status="FAILED",
            error_type=latest_status.get("error_type") or "ProcessInterrupted",
            failed_stage=latest_status.get("stage"),
            stage="FINISHED",
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        if latest_status.get("run_id"):
            _write_status(latest_status["run_id"], latest_status)
        try:
            ACTIVE_FILE.unlink(missing_ok=True)
        except OSError:
            pass

    return {
        "running": running,
        "active": active_meta if running else None,
        "latest": latest_status,
    }


def list_recent_runs(limit=8):
    if not RUNS_DIR.exists():
        return []
    locked = is_pipeline_locked()
    runs = []
    for path in sorted(RUNS_DIR.glob("*/status.json"), reverse=True):
        doc = _read_json(path)
        if not isinstance(doc, dict):
            continue
        if not locked and doc.get("status") == "RUNNING":
            doc = dict(doc, status="FAILED", error_type="ProcessInterrupted")
        runs.append(doc)
        if len(runs) >= limit:
            break
    return runs


def read_pipeline_log_tail(max_lines=35):
    if not LOG_FILE.exists():
        return ""
    try:
        text = LOG_FILE.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    lines = text.splitlines()
    return "\n".join(lines[-max_lines:])


def start_crawl_pipeline(max_pages=0, publish_s3=True):
    """Spawn processors/run_pipeline.py in the background so UI navigation never aborts it."""
    if is_pipeline_locked():
        raise RuntimeError("Đang có một tiến trình thu thập dữ liệu chạy nền. Vui lòng đợi hoàn tất hoặc dừng tiến trình hiện tại.")

    CONTROL_DIR.mkdir(parents=True, exist_ok=True)
    RUNS_DIR.mkdir(parents=True, exist_ok=True)

    python_exe = get_python_executable()
    script_path = ROOT / "processors/run_pipeline.py"
    if not script_path.exists():
        raise FileNotFoundError("Không tìm thấy processors/run_pipeline.py.")

    env = os.environ.copy()
    env.update({
        "AWS_REGION": AWS_REGION,
        "AWS_DEFAULT_REGION": AWS_REGION,
        "PYTHONUNBUFFERED": "1",
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
        "PIPELINE_BUCKET": BUCKET,
        "PIPELINE_PARQUET_KEY": PARQUET_KEY,
        "PIPELINE_CLEAN_KEY": CLEAN_KEY,
        "PIPELINE_PUBLISH": "true" if publish_s3 else "false",
        "PIPELINE_FORCE": "true",
        "PIPELINE_FRESH_DISCOVERY": "true",
        "PIPELINE_PARTIAL_PAGES": str(max(0, int(max_pages))),
    })

    popen_kwargs = {
        "cwd": str(ROOT),
        "env": env,
        "stdin": subprocess.DEVNULL,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    else:
        popen_kwargs["start_new_session"] = True

    with LOG_FILE.open("w", encoding="utf-8") as log_handle:
        process = subprocess.Popen(
            [str(python_exe), "-u", str(script_path), "--force"],
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            **popen_kwargs,
        )

    deadline = time.monotonic() + 2.5
    while time.monotonic() < deadline:
        if is_pipeline_locked() or process.poll() is not None:
            break
        time.sleep(0.15)

    return process.pid


def stop_crawl_pipeline():
    """Stop the running background pipeline tree cleanly when requested by ADMIN."""
    active_meta = _read_json(ACTIVE_FILE) if ACTIVE_FILE.exists() else None
    if not is_pipeline_locked() and not active_meta:
        return False

    pid = (active_meta or {}).get("pid")
    run_id = (active_meta or {}).get("run_id")

    if isinstance(pid, int) and pid > 0:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        else:
            try:
                os.killpg(pid, signal.SIGTERM)
            except OSError:
                try:
                    os.kill(pid, signal.SIGTERM)
                except OSError:
                    pass

    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline and is_pipeline_locked():
        time.sleep(0.15)

    if run_id:
        status_doc = _read_json(RUNS_DIR / run_id / "status.json") or {"run_id": run_id}
        failed_stage = status_doc.get("stage")
        status_doc.update(
            status="FAILED",
            error_type="CancelledByAdmin",
            failed_stage=failed_stage,
            stage="FINISHED",
            updated_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        _write_status(run_id, status_doc)

    try:
        ACTIVE_FILE.unlink(missing_ok=True)
    except OSError:
        pass
    return True
