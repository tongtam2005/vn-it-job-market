import json
import os
from datetime import datetime, date, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

RETENTION_DAYS = int(os.environ.get("EXPIRED_RETENTION_DAYS", "180"))


# ============================================================
# DUONG DAN DU LIEU
# ============================================================

BATCH_DIR = Path(
    "data/raw/itviec/batches"
)

CURRENT_DIR = Path(
    "data/current/itviec"
)

HISTORY_DIR = Path(
    "data/history/itviec"
)

CURRENT_FILE = (
    CURRENT_DIR
    / "current_jobs.json"
)


# ============================================================
# CAC FIELD DUNG DE PHAT HIEN JOB BI THAY DOI
# ============================================================

COMPARE_FIELDS = [
    "title",
    "company",
    "location_raw",

    "salary_text",
    "salary_min",
    "salary_max",
    "currency",
    "salary_unit",

    "skills_raw",

    "experience_raw",
    "experience_months",

    "level_raw",

    "industry",
    "employment_type",

    "description",

    "posted_date",
    "expired_date"
]


# ============================================================
# THOI GIAN
# ============================================================

def current_time():
    return datetime.now(
        ZoneInfo("Asia/Ho_Chi_Minh")
    ).isoformat(
        timespec="seconds"
    )


def parse_expired_reference(job):
    """Resolve the timestamp from which the 6-month expired retention countdown starts."""
    for field in ("expired_date", "expired_at", "last_seen", "crawl_time", "first_seen"):
        value = job.get(field)
        if not value:
            continue
        try:
            text = str(value).strip()
            if len(text) == 10:
                return datetime.combine(date.fromisoformat(text), time.max, ZoneInfo("Asia/Ho_Chi_Minh"))
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
            return parsed
        except (TypeError, ValueError):
            continue
    return None


def retention_exceeded(job, observed_at, retention_days=RETENTION_DAYS):
    if job.get("status") != "EXPIRED":
        return False
    ref = parse_expired_reference(job)
    if ref is None:
        return False
    return (observed_at - ref) >= timedelta(days=retention_days)


def deadline_passed(value, observed_at):
    """Only an explicit validThrough deadline proves expiry; absence never does."""
    if not value:
        return False
    try:
        text = str(value).strip()
        if len(text) == 10:
            deadline = datetime.combine(date.fromisoformat(text), time.max,
                                        ZoneInfo("Asia/Ho_Chi_Minh"))
        else:
            deadline = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if deadline.tzinfo is None:
                # Source timezone is ambiguous; do not infer expiry.
                return False
        return deadline < observed_at
    except (TypeError, ValueError):
        return False


# ============================================================
# TIM BATCH MOI NHAT
# ============================================================

def get_latest_batch_file():
    files = list(
        BATCH_DIR.glob(
            "itviec_batch_*.json"
        )
    )

    if not files:
        return None

    return max(
        files,
        key=lambda file:
            file.stat().st_mtime
    )


# ============================================================
# DOC JSON
# ============================================================

def load_json(file_path):
    return json.loads(
        file_path.read_text(
            encoding="utf-8"
        )
    )


# ============================================================
# DOC CURRENT
# ============================================================

def load_current():
    if not CURRENT_FILE.exists():
        return {
            "source": "ITVIEC",
            "updated_at": None,
            "job_count": 0,
            "jobs": []
        }

    return load_json(
        CURRENT_FILE
    )


# ============================================================
# CHUYEN LIST JOB THANH DICTIONARY
#
# job_id -> job
# ============================================================

def jobs_to_dict(jobs):
    result = {}

    for job in jobs:
        job_id = job.get(
            "job_id"
        )

        if job_id:
            result[job_id] = job

    return result


# ============================================================
# TIM CAC FIELD BI THAY DOI
# ============================================================

def get_changed_fields(
    old_job,
    new_job
):
    changed = []

    for field in COMPARE_FIELDS:
        old_value = old_job.get(
            field
        )

        new_value = new_job.get(
            field
        )

        if old_value != new_value:
            changed.append(
                field
            )

    return changed


# ============================================================
# TAO EVENT NEW
# ============================================================

def create_new_event(
    job,
    processed_at
):
    return {
        "event_type": "NEW",

        "job_id": job.get(
            "job_id"
        ),

        "source": "ITVIEC",

        "event_time":
            processed_at,

        "title": job.get(
            "title"
        ),

        "company": job.get(
            "company"
        ),

        "new_hash": job.get(
            "content_hash"
        )
    }


# ============================================================
# TAO EVENT UPDATED
# ============================================================

def create_updated_event(
    old_job,
    new_job,
    changed_fields,
    processed_at
):
    return {
        "event_type":
            "UPDATED",

        "job_id":
            new_job.get(
                "job_id"
            ),

        "source":
            "ITVIEC",

        "event_time":
            processed_at,

        "title":
            new_job.get(
                "title"
            ),

        "company":
            new_job.get(
                "company"
            ),

        "changed_fields":
            changed_fields,

        "old_hash":
            old_job.get(
                "content_hash"
            ),

        "new_hash":
            new_job.get(
                "content_hash"
            )
    }


# ============================================================
# TAO EVENT EXPIRED
# ============================================================

def create_expired_event(
    old_job,
    processed_at
):
    return {
        "event_type":
            "EXPIRED",

        "job_id":
            old_job.get(
                "job_id"
            ),

        "source":
            "ITVIEC",

        "event_time":
            processed_at,

        "title":
            old_job.get(
                "title"
            ),

        "company":
            old_job.get(
                "company"
            ),

        "last_seen":
            old_job.get(
                "last_seen"
            ),

        "old_hash":
            old_job.get(
                "content_hash"
            )
    }


# ============================================================
# LUU CURRENT
# ============================================================

def save_current(
    current_jobs,
    processed_at
):
    CURRENT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    sorted_jobs = sorted(
        current_jobs,
        key=lambda job:
            job.get(
                "job_id",
                ""
            )
    )

    result = {
        "source":
            "ITVIEC",

        "updated_at":
            processed_at,

        "job_count":
            len(sorted_jobs),

        "jobs":
            sorted_jobs
    }

    CURRENT_FILE.write_text(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )


# ============================================================
# LUU HISTORY
# ============================================================

def save_history(
    events,
    summary,
    processed_at
):
    HISTORY_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    timestamp = datetime.now(
        ZoneInfo(
            "Asia/Ho_Chi_Minh"
        )
    ).strftime(
        "%Y%m%d_%H%M%S"
    )

    output_file = (
        HISTORY_DIR
        / f"events_{timestamp}.json"
    )

    result = {
        "source":
            "ITVIEC",

        "processed_at":
            processed_at,

        "summary":
            summary,

        "events":
            events
    }

    output_file.write_text(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    return output_file


# ============================================================
# MAIN
# ============================================================

def main():

    print("=" * 70)
    print("SYNC ITVIEC CURRENT")
    print("=" * 70)

    # --------------------------------------------------------
    # 1. TIM BATCH MOI NHAT
    # --------------------------------------------------------

    input_file = (
        get_latest_batch_file()
    )

    if not input_file:
        print(
            "Khong tim thay batch."
        )
        return

    print(
        "Input:",
        input_file
    )

    # --------------------------------------------------------
    # 2. DOC BATCH
    # --------------------------------------------------------

    snapshot = load_json(
        input_file
    )

    incoming_jobs = snapshot.get(
        "jobs",
        []
    )

    # Batch test hien tai chi co 25 job.
    #
    # Vi vay snapshot_complete
    # se mac dinh la False.
    #
    # Chi khi nao crawl THANH CONG
    # TOAN BO ITviec thi moi cho phep
    # snapshot_complete = True.

    snapshot_complete = bool(
        snapshot.get(
            "snapshot_complete",
            False
        )
    )

    print(
        "Snapshot complete:",
        snapshot_complete
    )

    print(
        "Incoming jobs:",
        len(incoming_jobs)
    )

    # --------------------------------------------------------
    # 3. DOC CURRENT CU
    # --------------------------------------------------------

    old_current = load_current()

    old_jobs = old_current.get(
        "jobs",
        []
    )

    print(
        "Current jobs truoc sync:",
        len(old_jobs)
    )

    # --------------------------------------------------------
    # 4. CHUYEN THANH MAP THEO job_id
    # --------------------------------------------------------

    old_map = jobs_to_dict(
        old_jobs
    )

    incoming_map = jobs_to_dict(
        incoming_jobs
    )

    # Bat dau bang CURRENT cu.
    #
    # Dieu nay rat quan trong neu
    # snapshot hien tai chua day du.

    next_current = dict(
        old_map
    )

    # --------------------------------------------------------
    # 5. BIEN DEM
    # --------------------------------------------------------

    events = []

    new_count = 0

    updated_count = 0

    unchanged_count = 0

    expired_count = 0

    processed_at = current_time()

    # ========================================================
    # NEW / UPDATED / UNCHANGED
    # ========================================================

    for job_id, new_job in (
        incoming_map.items()
    ):

        old_job = old_map.get(
            job_id
        )

        # ----------------------------------------------------
        # CASE 1: NEW
        # ----------------------------------------------------

        if old_job is None:

            new_count += 1

            new_job[
                "status"
            ] = "ACTIVE"

            # first_seen:
            # neu RAW da co thi giu lai.
            #
            # neu chua co thi dung
            # processed_at.

            if not new_job.get(
                "first_seen"
            ):
                new_job[
                    "first_seen"
                ] = processed_at

            # Job vua duoc nhin thay
            # trong lan sync nay.

            new_job[
                "last_seen"
            ] = processed_at

            # Them vao CURRENT

            next_current[
                job_id
            ] = new_job

            # Them event NEW

            events.append(
                create_new_event(
                    new_job,
                    processed_at
                )
            )

            continue

        # ----------------------------------------------------
        # JOB DA TON TAI
        # ----------------------------------------------------

        # first_seen phai GIU NGUYEN
        # tu CURRENT cu.

        new_job[
            "first_seen"
        ] = old_job.get(
            "first_seen"
        )

        # last_seen cap nhat
        # theo lan sync moi.

        new_job[
            "last_seen"
        ] = processed_at

        new_job[
            "status"
        ] = "ACTIVE"

        # ----------------------------------------------------
        # SO SANH CAC FIELD
        # ----------------------------------------------------

        changed_fields = (
            get_changed_fields(
                old_job,
                new_job
            )
        )

        # ----------------------------------------------------
        # CASE 2: UPDATED
        # ----------------------------------------------------

        if changed_fields:

            updated_count += 1

            events.append(
                create_updated_event(
                    old_job,
                    new_job,
                    changed_fields,
                    processed_at
                )
            )

        # ----------------------------------------------------
        # CASE 3: UNCHANGED
        # ----------------------------------------------------

        else:

            unchanged_count += 1

        # Du UPDATED hay UNCHANGED
        # thi job van ACTIVE
        # trong CURRENT.

        next_current[
            job_id
        ] = new_job

    # ========================================================
    # EXPIRED
    # ========================================================

    # CHI duoc phep tim EXPIRED
    # neu snapshot la TOAN BO SOURCE
    # va crawl thanh cong day du.
    #
    # Batch 25 job hien tai:
    #
    # snapshot_complete = False
    #
    # nen TUYET DOI KHONG duoc
    # danh dau job khac la EXPIRED.

    if snapshot_complete:

        incoming_ids = set(
            incoming_map.keys()
        )

        old_ids = set(
            old_map.keys()
        )

        missing_ids = (
            old_ids
            - incoming_ids
        )

        for job_id in missing_ids:

            old_job = next_current.get(
                job_id
            )
            if not old_job or old_job.get("status") == "EXPIRED":
                continue

            old_job["status"] = "EXPIRED"
            old_job.setdefault("expired_at", processed_at)
            expired_count += 1

            event = create_expired_event(
                old_job,
                processed_at
            )
            event["reason"] = "MISSING_FROM_FULL_SNAPSHOT"
            events.append(event)

    else:

        print()

        print(
            "Snapshot chua day du."
        )

        print(
            "KHONG danh dau "
            "job EXPIRED."
        )

    # ========================================================
    # LUU CURRENT
    # ========================================================

    # Retain expired records for audit/history, exclude through existing ACTIVE views.
    # Reopened jobs with a future deadline return to ACTIVE on the next observation.
    observed_at = datetime.fromisoformat(processed_at)
    for job_id, job in next_current.items():
        if deadline_passed(job.get("expired_date"), observed_at):
            previous_status = old_map.get(job_id, {}).get("status")
            job["status"] = "EXPIRED"
            if previous_status != "EXPIRED":
                event = create_expired_event(job, processed_at)
                event["reason"] = "EXPLICIT_SOURCE_DEADLINE"
                events.append(event)
                expired_count += 1

    purged_ids = [
        job_id for job_id, job in next_current.items()
        if retention_exceeded(job, observed_at, RETENTION_DAYS)
    ]
    purged_count = 0
    for job_id in purged_ids:
        purged_job = next_current.pop(job_id)
        purged_count += 1
        purge_event = create_expired_event(purged_job, processed_at)
        purge_event["event_type"] = "PURGED_EXPIRED"
        purge_event["reason"] = f"EXPIRED_RETENTION_{RETENTION_DAYS}D_EXCEEDED"
        events.append(purge_event)

    next_jobs = list(
        next_current.values()
    )

    save_current(
        next_jobs,
        processed_at
    )

    # ========================================================
    # TAO SUMMARY
    # ========================================================

    summary = {

        "snapshot_complete":
            snapshot_complete,

        "incoming_count":
            len(incoming_jobs),

        "new_count":
            new_count,

        "updated_count":
            updated_count,

        "unchanged_count":
            unchanged_count,

        "expired_count":
            expired_count,

        "purged_count":
            purged_count,

        "current_count":
            len(next_jobs)
    }

    # ========================================================
    # LUU HISTORY
    # ========================================================

    history_file = save_history(
        events,
        summary,
        processed_at
    )

    # ========================================================
    # IN KET QUA
    # ========================================================

    print()
    print("=" * 70)
    print("KET QUA SYNC")
    print("=" * 70)

    print(
        "NEW:",
        new_count
    )

    print(
        "UPDATED:",
        updated_count
    )

    print(
        "UNCHANGED:",
        unchanged_count
    )

    print(
        "EXPIRED:",
        expired_count
    )

    print(
        "CURRENT:",
        len(next_jobs)
    )

    print()

    print(
        "Current file:",
        CURRENT_FILE
    )

    print(
        "History file:",
        history_file
    )


# ============================================================
# RUN
# ============================================================

if __name__ == "__main__":
    main()
