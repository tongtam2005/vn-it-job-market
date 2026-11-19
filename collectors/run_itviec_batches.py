import json
import math
import subprocess
import sys
import time
from pathlib import Path


PROJECT_ROOT = (
    Path(__file__)
    .resolve()
    .parents[1]
)

RAW_ITVIEC_DIR = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "itviec"
)

BATCH_DIR = (
    RAW_ITVIEC_DIR
    / "batches"
)

BATCH_SIZE = 25

INTER_BATCH_DELAY_SECONDS = 15


def get_latest_discovery_file():
    files = list(
        RAW_ITVIEC_DIR.glob(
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


def read_discovery_urls(
    discovery_file
):
    try:
        data = json.loads(
            discovery_file.read_text(
                encoding="utf-8"
            )
        )

    except Exception as error:
        print(
            "Khong doc duoc discovery file:"
        )
        print(error)
        return None

    if isinstance(data, list):
        urls = data

    elif isinstance(data, dict):
        possible_keys = [
            "urls",
            "job_urls",
            "jobs",
            "job_links",
            "links",
        ]

        urls = None

        for key in possible_keys:
            value = data.get(key)

            if isinstance(value, list):
                urls = value
                break

        if urls is None:
            print(
                "Khong tim thay danh sach URL "
                "trong discovery file."
            )

            print(
                "Cac key hien co:",
                list(data.keys())
            )

            return None

    else:
        print(
            "Discovery file co dinh dang "
            "khong hop le."
        )

        return None

    normalized_urls = []

    for item in urls:
        if isinstance(item, str):
            url = item.strip()

        elif isinstance(item, dict):
            url = (
                item.get("url")
                or item.get("job_url")
                or item.get("link")
            )

            if isinstance(url, str):
                url = url.strip()

        else:
            url = None

        if url:
            normalized_urls.append(
                url
            )

    unique_urls = list(
        dict.fromkeys(
            normalized_urls
        )
    )

    return unique_urls


def get_auto_batch_range():
    discovery_file = (
        get_latest_discovery_file()
    )

    if discovery_file is None:
        print()
        print(
            "Khong tim thay discovery file."
        )

        print(
            "Hay chay truoc:"
        )

        print(
            "python collectors/"
            "discover_itviec_jobs.py"
        )

        return None, None

    urls = read_discovery_urls(
        discovery_file
    )

    if urls is None:
        return None, None

    total_urls = len(
        urls
    )

    if total_urls == 0:
        print(
            "Discovery file khong co URL."
        )

        return None, None

    total_batches = math.ceil(
        total_urls
        / BATCH_SIZE
    )

    print()
    print("-" * 70)
    print("AUTO BATCH DETECTION")
    print("-" * 70)

    print(
        "Discovery file:",
        discovery_file.relative_to(
            PROJECT_ROOT
        )
    )

    print(
        "Tong URL unique:",
        total_urls
    )

    print(
        "Batch size:",
        BATCH_SIZE
    )

    print(
        "Tong so batch:",
        total_batches
    )

    print(
        "Tu dong chay:",
        f"1 -> {total_batches}"
    )

    return (
        1,
        total_batches
    )


def get_batch_range():
    argument_count = (
        len(sys.argv) - 1
    )

    if argument_count == 0:
        return (
            get_auto_batch_range()
        )

    if argument_count == 1:
        try:
            batch_number = int(
                sys.argv[1]
            )

        except ValueError:
            print(
                "Batch number phai la so nguyen."
            )

            return None, None

        if batch_number < 1:
            print(
                "Batch number phai >= 1."
            )

            return None, None

        return (
            batch_number,
            batch_number
        )

    if argument_count == 2:
        try:
            start_batch = int(
                sys.argv[1]
            )

            end_batch = int(
                sys.argv[2]
            )

        except ValueError:
            print(
                "Batch number phai la so nguyen."
            )

            return None, None

        if start_batch < 1:
            print(
                "start_batch phai >= 1."
            )

            return None, None

        if end_batch < start_batch:
            print(
                "end_batch phai >= start_batch."
            )

            return None, None

        return (
            start_batch,
            end_batch
        )

    print(
        "Cach dung:"
    )

    print()

    print(
        "Tu dong chay toan bo:"
    )

    print(
        "python collectors/"
        "run_itviec_batches.py"
    )

    print()

    print(
        "Chay mot batch:"
    )

    print(
        "python collectors/"
        "run_itviec_batches.py 5"
    )

    print()

    print(
        "Chay mot khoang batch:"
    )

    print(
        "python collectors/"
        "run_itviec_batches.py 5 10"
    )

    return None, None


def get_latest_batch_file(
    batch_number
):
    pattern = (
        f"itviec_batch_"
        f"{batch_number:03d}_"
        f"*.json"
    )

    files = list(
        BATCH_DIR.glob(
            pattern
        )
    )

    if not files:
        return None

    return max(
        files,
        key=lambda file:
            file.stat().st_mtime
    )


def validate_batch_file(
    batch_file,
    expected_batch_number
):
    try:
        data = json.loads(
            batch_file.read_text(
                encoding="utf-8"
            )
        )

    except Exception as error:
        print(
            "Khong doc duoc batch file:"
        )

        print(
            error
        )

        return False

    batch_number = data.get(
        "batch_number"
    )

    expected_count = data.get(
        "expected_count",
        0
    )

    success_count = data.get(
        "success_count",
        0
    )

    failed_count = data.get(
        "failed_count",
        0
    )

    batch_complete = data.get(
        "batch_complete",
        False
    )

    stopped_early = data.get(
        "stopped_early",
        False
    )

    jobs = data.get(
        "jobs",
        []
    )

    job_ids = [
        job.get("job_id")
        for job in jobs
        if job.get("job_id")
    ]

    unique_job_ids = set(
        job_ids
    )

    print()
    print("-" * 70)
    print("KIEM TRA BATCH")
    print("-" * 70)

    print(
        "File:",
        batch_file.relative_to(
            PROJECT_ROOT
        )
    )

    print(
        "Batch number:",
        batch_number
    )

    print(
        "Expected:",
        expected_count
    )

    print(
        "Success:",
        success_count
    )

    print(
        "Failed:",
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
        "Job ID unique:",
        len(unique_job_ids)
    )

    valid = (
        batch_number
        == expected_batch_number
        and batch_complete is True
        and stopped_early is False
        and failed_count == 0
        and success_count
        == expected_count
        and len(jobs)
        == expected_count
        and len(unique_job_ids)
        == expected_count
    )

    if valid:
        print(
            "KET LUAN: BATCH HOP LE"
        )

    else:
        print(
            "KET LUAN: BATCH KHONG HOP LE"
        )

    return valid


def run_collector(
    batch_number
):
    command = [
        sys.executable,
        str(
            PROJECT_ROOT
            / "collectors"
            / "itviec_batch_collector.py"
        ),
        str(
            batch_number
        ),
    ]

    result = subprocess.run(
        command,
        cwd=PROJECT_ROOT,
    )

    return (
        result.returncode == 0
    )


def run_sync():
    command = [
        sys.executable,
        str(
            PROJECT_ROOT
            / "processors"
            / "sync_itviec_current.py"
        ),
    ]

    result = subprocess.run(
        command,
        cwd=PROJECT_ROOT,
    )

    return (
        result.returncode == 0
    )


def main():
    print("=" * 70)
    print("ITVIEC MULTI-BATCH RUNNER")
    print("=" * 70)

    start_batch, end_batch = (
        get_batch_range()
    )

    if start_batch is None:
        return

    print()
    print(
        "Start batch:",
        start_batch
    )

    print(
        "End batch:",
        end_batch
    )

    print(
        "Inter batch delay:",
        INTER_BATCH_DELAY_SECONDS,
        "seconds"
    )

    print()

    completed_batches = []

    try:
        for batch_number in range(
            start_batch,
            end_batch + 1
        ):
            print()
            print("=" * 70)

            print(
                f"BAT DAU BATCH "
                f"{batch_number}"
            )

            print("=" * 70)

            collector_ok = (
                run_collector(
                    batch_number
                )
            )

            if not collector_ok:
                print()
                print(
                    "Collector bi loi."
                )

                print(
                    "DUNG TOAN BO RUNNER."
                )

                break

            batch_file = (
                get_latest_batch_file(
                    batch_number
                )
            )

            if not batch_file:
                print()
                print(
                    "Khong tim thay "
                    "batch file."
                )

                print(
                    "DUNG TOAN BO RUNNER."
                )

                break

            batch_valid = (
                validate_batch_file(
                    batch_file,
                    batch_number
                )
            )

            if not batch_valid:
                print()
                print(
                    "Batch khong hoan chinh."
                )

                print(
                    "KHONG sync CURRENT."
                )

                print(
                    "DUNG TOAN BO RUNNER."
                )

                break

            print()
            print("-" * 70)
            print("SYNC CURRENT")
            print("-" * 70)

            sync_ok = run_sync()

            if not sync_ok:
                print()
                print(
                    "Sync CURRENT bi loi."
                )

                print(
                    "DUNG TOAN BO RUNNER."
                )

                break

            completed_batches.append(
                batch_number
            )

            print()
            print(
                f"BATCH {batch_number} "
                f"HOAN THANH"
            )

            if batch_number < end_batch:
                print()

                print(
                    "Cho",
                    INTER_BATCH_DELAY_SECONDS,
                    "giay truoc batch tiep theo..."
                )

                time.sleep(
                    INTER_BATCH_DELAY_SECONDS
                )

    except KeyboardInterrupt:
        print()
        print()

        print(
            "Nguoi dung dung chuong trinh."
        )

        print(
            "Khong chay batch tiep theo."
        )

    print()
    print("=" * 70)
    print("KET QUA MULTI-BATCH")
    print("=" * 70)

    print(
        "Batch yeu cau:",
        f"{start_batch} -> {end_batch}"
    )

    print(
        "Batch hoan thanh:",
        completed_batches
    )

    print(
        "So batch hoan thanh:",
        len(completed_batches)
    )

    print("=" * 70)


if __name__ == "__main__":
    main()