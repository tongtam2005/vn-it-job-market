"""ADMIN expired-job UI hiding + automatic 6-month (180-day) hard-purge controller."""
from datetime import date, datetime, time, timedelta
import json
import os
from pathlib import Path
import subprocess
from zoneinfo import ZoneInfo

from auth.auth_session_login import current_user
from services.service_pipeline_crawl import get_python_executable, is_pipeline_locked
from storage.storage_s3_json_store import BUCKET, S3Store, StorageError

ROOT = Path(__file__).resolve().parents[2]
CONTROL_DIR = ROOT / "data/control"
CURRENT_FILE = ROOT / "data/current/itviec/current_jobs.json"
LOCAL_HIDDEN_FILE = CONTROL_DIR / "expired_hidden.json"
RETENTION_CHECK_FILE = CONTROL_DIR / "last_retention_check.json"

VIETNAM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
RETENTION_DAYS = int(os.environ.get("EXPIRED_RETENTION_DAYS", "180"))
S3_PREFIX = "control/moderation/"
S3_FILENAME = "expired_hidden.json"


def _require_admin():
    user = current_user()
    if user is None or user.get("role") != "ADMIN":
        raise PermissionError("Chỉ Quản trị viên (ADMIN) mới được thực hiện thao tác này.")
    return user


def _default_doc():
    return {"schema_version": 1, "updated_at": None, "hidden_jobs": {}}


def _read_local_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def _write_local_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _s3_store():
    return S3Store(bucket=BUCKET, prefix=S3_PREFIX)


def load_hidden_expired_map():
    """Load hidden expired job map from S3 (with local mirror fallback)."""
    try:
        doc, etag = _s3_store().read(S3_FILENAME, _default_doc())
        hidden = doc.get("hidden_jobs")
        if isinstance(hidden, dict):
            if etag is not None:
                _write_local_json(LOCAL_HIDDEN_FILE, doc)
                return hidden
    except StorageError:
        pass
    except Exception:
        pass

    local_doc = _read_local_json(LOCAL_HIDDEN_FILE)
    if isinstance(local_doc, dict) and isinstance(local_doc.get("hidden_jobs"), dict):
        return local_doc["hidden_jobs"]
    return {}


def hidden_expired_ids():
    return set(load_hidden_expired_map().keys())


def hide_expired_jobs(jobs):
    """Hide given EXPIRED job records from the Admin job management list (preserving underlying data for 6 months)."""
    admin = _require_admin()
    stamp = datetime.now(VIETNAM_TZ).isoformat(timespec="seconds")
    valid_items = {}
    for item in jobs or []:
        jid = str(item.get("job_id") or "").strip()
        if not jid or item.get("status") != "EXPIRED":
            continue
        valid_items[jid] = {
            "job_id": jid,
            "title": str(item.get("title") or ""),
            "company": str(item.get("company") or ""),
            "location": str(item.get("location") or ""),
            "hidden_at": stamp,
            "hidden_by": admin["user_id"],
        }

    if not valid_items:
        return 0

    added_count = 0
    final_doc = None

    try:
        store = _s3_store()

        def mutate(doc):
            nonlocal added_count, final_doc
            doc.setdefault("schema_version", 1)
            hidden = doc.setdefault("hidden_jobs", {})
            added = 0
            for jid, meta in valid_items.items():
                if jid not in hidden:
                    added += 1
                hidden[jid] = meta
            added_count = added
            doc["updated_at"] = stamp
            final_doc = dict(doc)
            return added

        store.update(S3_FILENAME, _default_doc(), mutate)
        if final_doc:
            _write_local_json(LOCAL_HIDDEN_FILE, final_doc)
        return added_count
    except Exception:
        local_doc = _read_local_json(LOCAL_HIDDEN_FILE) or _default_doc()
        hidden = local_doc.setdefault("hidden_jobs", {})
        for jid, meta in valid_items.items():
            if jid not in hidden:
                added_count += 1
            hidden[jid] = meta
        local_doc["updated_at"] = stamp
        _write_local_json(LOCAL_HIDDEN_FILE, local_doc)
        return added_count


def unhide_expired_jobs(job_ids=None):
    """Unhide selected (or all if job_ids is None) expired jobs so they appear in Admin job management again."""
    _require_admin()
    stamp = datetime.now(VIETNAM_TZ).isoformat(timespec="seconds")
    target_set = None if job_ids is None else {str(x).strip() for x in job_ids if str(x).strip()}
    removed_count = 0
    final_doc = None

    try:
        store = _s3_store()

        def mutate(doc):
            nonlocal removed_count, final_doc
            hidden = doc.setdefault("hidden_jobs", {})
            if target_set is None:
                removed = len(hidden)
                hidden.clear()
            else:
                removed = 0
                for jid in target_set:
                    if jid in hidden:
                        hidden.pop(jid, None)
                        removed += 1
            removed_count = removed
            doc["updated_at"] = stamp
            final_doc = dict(doc)
            return removed

        store.update(S3_FILENAME, _default_doc(), mutate)
        if final_doc:
            _write_local_json(LOCAL_HIDDEN_FILE, final_doc)
        return removed_count
    except Exception:
        local_doc = _read_local_json(LOCAL_HIDDEN_FILE) or _default_doc()
        hidden = local_doc.setdefault("hidden_jobs", {})
        if target_set is None:
            removed_count = len(hidden)
            hidden.clear()
        else:
            for jid in target_set:
                if jid in hidden:
                    hidden.pop(jid, None)
                    removed_count += 1
        local_doc["updated_at"] = stamp
        _write_local_json(LOCAL_HIDDEN_FILE, local_doc)
        return removed_count


def _parse_expired_dt(job):
    for field in ("expired_date", "expired_at", "last_seen", "crawl_time", "first_seen"):
        value = job.get(field)
        if not value:
            continue
        try:
            text = str(value).strip()
            if len(text) == 10:
                return datetime.combine(date.fromisoformat(text), time.max, VIETNAM_TZ)
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=VIETNAM_TZ)
            return parsed.astimezone(VIETNAM_TZ)
        except (TypeError, ValueError):
            continue
    return None


def inspect_expired_retention(retention_days=RETENTION_DAYS):
    """Build a detailed retention report of all EXPIRED jobs currently stored in data/current."""
    _require_admin()
    hidden_map = load_hidden_expired_map()
    last_check = _read_local_json(RETENTION_CHECK_FILE) or {}
    now_vn = datetime.now(VIETNAM_TZ)

    doc = _read_local_json(CURRENT_FILE) or {}
    jobs = doc.get("jobs", []) if isinstance(doc, dict) else []

    rows = []
    due_count = 0
    hidden_count = 0
    visible_count = 0

    for job in jobs:
        if job.get("status") != "EXPIRED":
            continue
        jid = str(job.get("job_id") or "")
        ref_dt = _parse_expired_dt(job)
        if ref_dt is not None:
            elapsed = now_vn - ref_dt
            age_days = max(0, int(elapsed.total_seconds() // 86400))
            due = elapsed >= timedelta(days=retention_days)
            purge_on = (ref_dt + timedelta(days=retention_days)).strftime("%d/%m/%Y")
            expired_display = ref_dt.strftime("%d/%m/%Y")
        else:
            age_days = 0
            due = False
            purge_on = "—"
            expired_display = "—"

        is_hidden = jid in hidden_map
        if is_hidden:
            hidden_count += 1
        else:
            visible_count += 1
        if due:
            due_count += 1

        days_left = 0 if due else max(0, retention_days - age_days)
        rows.append({
            "job_id": jid,
            "title": job.get("title") or "",
            "company": job.get("company") or "",
            "location": job.get("location") or job.get("location_raw") or "",
            "expired_date": expired_display,
            "age_days": age_days,
            "days_left": days_left,
            "purge_date": purge_on,
            "ui_state": "Đã ẩn khỏi danh sách" if is_hidden else "Đang hiện trong danh sách",
            "is_hidden": is_hidden,
            "due": due,
        })

    rows.sort(key=lambda item: (-item["age_days"], item["job_id"]))
    return {
        "retention_days": retention_days,
        "total_expired": len(rows),
        "hidden_count": hidden_count,
        "visible_count": visible_count,
        "due_count": due_count,
        "last_check": last_check,
        "rows": rows,
    }


def ensure_daily_retention_check(retention_days=RETENTION_DAYS):
    """Lightweight once-per-day check: automatically purges >=6-month EXPIRED jobs in the background."""
    now_vn = datetime.now(VIETNAM_TZ)
    today_vn = now_vn.date().isoformat()
    last_check = _read_local_json(RETENTION_CHECK_FILE)
    if isinstance(last_check, dict) and last_check.get("checked_day") == today_vn:
        return False

    if is_pipeline_locked() or not CURRENT_FILE.exists():
        return False

    doc = _read_local_json(CURRENT_FILE)
    if not isinstance(doc, dict):
        return False

    jobs = doc.get("jobs", [])
    has_due = False
    expired_total = 0
    for job in jobs:
        if job.get("status") != "EXPIRED":
            continue
        expired_total += 1
        ref_dt = _parse_expired_dt(job)
        if ref_dt is not None and (now_vn - ref_dt) >= timedelta(days=retention_days):
            has_due = True
            break

    if not has_due:
        _write_local_json(
            RETENTION_CHECK_FILE,
            {
                "checked_day": today_vn,
                "checked_at": now_vn.isoformat(timespec="seconds"),
                "retention_days": retention_days,
                "purged_count": 0,
                "expired_remaining": expired_total,
            },
        )
        return False

    # Spawn background atomic purge + S3 publication when >=1 jobs reached 6 months.
    python_exe = get_python_executable()
    script_path = ROOT / "processors/purge_expired_jobs.py"
    env = os.environ.copy()
    env.update({
        "AWS_REGION": "ap-southeast-1",
        "AWS_DEFAULT_REGION": "ap-southeast-1",
        "PYTHONUNBUFFERED": "1",
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
        "PIPELINE_BUCKET": BUCKET,
        "PIPELINE_PARQUET_KEY": "analytics/itviec/current_jobs.parquet",
        "PIPELINE_CLEAN_KEY": "clean/itviec/current_jobs_clean.json",
        "PIPELINE_PUBLISH": "true",
        "EXPIRED_RETENTION_DAYS": str(retention_days),
    })
    popen_kwargs = {"cwd": str(ROOT), "env": env, "stdin": subprocess.DEVNULL,
                    "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    else:
        popen_kwargs["start_new_session"] = True
    subprocess.Popen([str(python_exe), "-u", str(script_path), str(retention_days)], **popen_kwargs)
    return True


def run_manual_retention_check(retention_days=RETENTION_DAYS):
    """Run the 6-month retention check synchronously on ADMIN request and return summary."""
    _require_admin()
    if is_pipeline_locked():
        raise RuntimeError("Đang có tiến trình thu thập hoặc xử lý dữ liệu chạy nền. Vui lòng thử lại sau.")
    import sys
    if str(ROOT / "processors") not in sys.path:
        sys.path.insert(0, str(ROOT / "processors"))
    from purge_expired_jobs import run_retention_purge
    os.environ.setdefault("PIPELINE_BUCKET", BUCKET)
    os.environ.setdefault("PIPELINE_PARQUET_KEY", "analytics/itviec/current_jobs.parquet")
    os.environ.setdefault("PIPELINE_CLEAN_KEY", "clean/itviec/current_jobs_clean.json")
    return run_retention_purge(retention_days=retention_days, publish=True)
