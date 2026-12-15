import os
import json
import math
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from crawl_support import session as retry_session, URLCheckpoint, atomic_json

from itviec_collector import collect_job


# ============================================================
# CONFIG
# ============================================================

DISCOVERY_DIR = Path(
    "data/raw/itviec"
)

BATCH_DIR = Path(
    "data/raw/itviec/batches"
)

BATCH_SIZE = 25

REQUEST_DELAY_SECONDS = 2


# ============================================================
# TIM FILE DISCOVERY MOI NHAT
# ============================================================

def get_latest_discovery_file():
    explicit = os.environ.get("PIPELINE_DISCOVERY_FILE")
    if explicit:
        return Path(explicit)
    files = list(
        DISCOVERY_DIR.glob(
            "itviec_urls_*.json"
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
# DOC BATCH NUMBER TU COMMAND LINE
#
# Vi du:
#
# python collectors/itviec_batch_collector.py 2
# ============================================================

def get_batch_number():
    if len(sys.argv) < 2:
        print(
            "Thieu batch number."
        )

        print()
        print(
            "Vi du:"
        )

        print(
            "python collectors/"
            "itviec_batch_collector.py 2"
        )

        return None

    try:
        batch_number = int(
            sys.argv[1]
        )

    except ValueError:
        print(
            "Batch number phai la so nguyen."
        )

        return None

    if batch_number < 1:
        print(
            "Batch number phai >= 1."
        )

        return None

    return batch_number


# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 70)
    print("ITVIEC BATCH COLLECTOR")
    print("=" * 70)

    # --------------------------------------------------------
    # Lay batch number
    # --------------------------------------------------------

    batch_number = (
        get_batch_number()
    )

    if batch_number is None:
        return

    # --------------------------------------------------------
    # Tim discovery file
    # --------------------------------------------------------

    discovery_file = (
        get_latest_discovery_file()
    )

    if not discovery_file:
        print(
            "Khong tim thay discovery file."
        )

        return

    data = json.loads(
        discovery_file.read_text(
            encoding="utf-8"
        )
    )

    job_urls = data.get(
        "job_urls",
        []
    )

    total_urls = len(
        job_urls
    )

    if total_urls == 0:
        print(
            "Discovery file khong co URL."
        )

        return

    # --------------------------------------------------------
    # Tinh so batch
    # --------------------------------------------------------

    total_batches = math.ceil(
        total_urls
        / BATCH_SIZE
    )

    if batch_number > total_batches:
        print(
            "Batch number khong hop le."
        )

        print(
            "Tong so batch:",
            total_batches
        )

        return

    # --------------------------------------------------------
    # Lay URL trong batch
    # --------------------------------------------------------

    start_index = (
        batch_number - 1
    ) * BATCH_SIZE

    end_index = min(
        start_index + BATCH_SIZE,
        total_urls
    )

    batch_urls = job_urls[
        start_index:end_index
    ]

    print(
        "Discovery file:",
        discovery_file
    )

    print(
        "Tong URL discovery:",
        total_urls
    )

    print(
        "Batch number:",
        batch_number
    )

    print(
        "Tong so batch:",
        total_batches
    )

    print(
        "Batch size:",
        BATCH_SIZE
    )

    print(
        "Index:",
        f"{start_index} -> {end_index - 1}"
    )

    print(
        "So URL trong batch:",
        len(batch_urls)
    )

    print()

    # --------------------------------------------------------
    # Crawl time chung cho batch
    # --------------------------------------------------------

    crawl_time = (
        datetime.now(
            timezone.utc
        ).isoformat()
    )

    # --------------------------------------------------------
    # Ket qua
    # --------------------------------------------------------

    jobs = []

    failed_urls = []

    stopped_early = False

    # --------------------------------------------------------
    # Dung Session chung
    #
    # Khong tao HTTP connection moi cho tung request.
    # --------------------------------------------------------

    checkpoint = URLCheckpoint(discovery_file)
    with retry_session() as session:

        for index, url in enumerate(
            batch_urls,
            start=1
        ):

            print(
                f"[{index}/{len(batch_urls)}]"
            )

            print(
                url
            )

            # ------------------------------------------------
            # collect_job tra ve:
            #
            # job, error
            # ------------------------------------------------

            try:
                job = checkpoint.get(url)
                error = None
                if job is None:
                    job, error = collect_job(session, url, crawl_time)
                    checkpoint.record(url, job, error)

            except Exception as exc:
                job = None

                error = (
                    "UNEXPECTED_ERROR: "
                    + str(exc)
                )

            # ------------------------------------------------
            # Thanh cong
            # ------------------------------------------------

            if job is not None:

                jobs.append(
                    job
                )

                print(
                    "OK:",
                    job.get(
                        "job_id"
                    ),
                    "-",
                    job.get(
                        "title"
                    )
                )

            # ------------------------------------------------
            # That bai
            # ------------------------------------------------

            else:

                failed_urls.append({
                    "url": url,
                    "error": error
                })

                print(
                    "FAILED:",
                    error
                )

                # --------------------------------------------
                # Neu website chan / rate limit
                # => DUNG batch ngay.
                # --------------------------------------------

                if error in [
                    "HTTP_403",
                    "HTTP_429"
                ]:

                    print()
                    print(
                        "Phat hien",
                        error
                    )

                    print(
                        "Dung batch de tranh "
                        "gui them request."
                    )

                    stopped_early = True

                    break

            print()

            # ------------------------------------------------
            # Delay giua 2 request
            # ------------------------------------------------

            if index < len(
                batch_urls
            ):
                time.sleep(
                    random.uniform(
                        REQUEST_DELAY_SECONDS * 0.9,
                        REQUEST_DELAY_SECONDS * 1.6,
                    )
                )

    # --------------------------------------------------------
    # Danh gia batch
    # --------------------------------------------------------

    expected_count = len(
        batch_urls
    )

    success_count = len(
        jobs
    )

    failed_count = len(
        failed_urls
    )

    batch_complete = (
        not stopped_early
        and success_count
        == expected_count
        and failed_count
        == 0
    )

    # --------------------------------------------------------
    # Save batch
    # --------------------------------------------------------

    BATCH_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    timestamp = (
        datetime.now(
            timezone.utc
        )
        .strftime(
            "%Y%m%d_%H%M%S_%f"
        )
    )

    output_file = (
        BATCH_DIR
        / (
            f"itviec_batch_"
            f"{batch_number:03d}_"
            f"{timestamp}.json"
        )
    )

    output_data = {
        "source":
            "itviec",

        "discovery_file":
            str(discovery_file),

        "batch_number":
            batch_number,

        "total_batches":
            total_batches,

        "batch_size":
            BATCH_SIZE,

        "start_index":
            start_index,

        "end_index":
            end_index,

        "expected_count":
            expected_count,

        "success_count":
            success_count,

        "failed_count":
            failed_count,

        "batch_complete":
            batch_complete,

        # Mot batch rieng le KHONG phai
        # full snapshot.
        "snapshot_complete":
            False,

        "stopped_early":
            stopped_early,

        "crawl_time":
            crawl_time,

        "jobs":
            jobs,

        "failed_urls":
            failed_urls
    }

    atomic_json(output_file, output_data)

    # --------------------------------------------------------
    # Result
    # --------------------------------------------------------

    print("=" * 70)
    print("KET QUA BATCH")
    print("=" * 70)

    print(
        "Batch:",
        f"{batch_number}/{total_batches}"
    )

    print(
        "Du kien:",
        expected_count
    )

    print(
        "Thanh cong:",
        success_count
    )

    print(
        "That bai:",
        failed_count
    )

    print(
        "Batch complete:",
        batch_complete
    )

    print(
        "Stopped early:",
        stopped_early
    )

    print(
        "File:",
        output_file
    )

    print("=" * 70)


if __name__ == "__main__":
    main()