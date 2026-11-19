import json
from pathlib import Path


BATCH_DIR = Path("data/raw/itviec/batches")


def get_latest_batch():
    files = list(
        BATCH_DIR.glob("itviec_batch_*.json")
    )

    if not files:
        return None

    return max(
        files,
        key=lambda file: file.stat().st_mtime
    )


def main():
    print("=" * 70)
    print("KIEM TRA BATCH ITVIEC")
    print("=" * 70)

    batch_file = get_latest_batch()

    if not batch_file:
        print("Khong tim thay batch file.")
        return

    print("File:", batch_file)

    data = json.loads(
        batch_file.read_text(
            encoding="utf-8"
        )
    )

    jobs = data.get("jobs", [])

    print("Batch number:", data.get("batch_number"))
    print("Success count:", data.get("success_count"))
    print("Failed count:", data.get("failed_count"))
    print("So job thuc te:", len(jobs))

    required_fields = [
        "job_id",
        "source_job_id",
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

        "industry",
        "employment_type",

        "description",

        "posted_date",
        "expired_date",

        "source",
        "url",

        "first_seen",
        "last_seen",
        "crawl_time",

        "status",
        "content_hash",

        "raw_data",
        "schema_version"
    ]

    missing_fields = []
    duplicate_ids = []

    seen_ids = set()

    empty_title = 0
    empty_company = 0
    empty_location = 0
    empty_skills = 0
    invalid_source = 0
    invalid_status = 0

    for index, job in enumerate(
        jobs,
        start=1
    ):
        for field in required_fields:
            if field not in job:
                missing_fields.append({
                    "index": index,
                    "job_id": job.get("job_id"),
                    "field": field
                })

        job_id = job.get("job_id")

        if job_id in seen_ids:
            duplicate_ids.append(job_id)

        seen_ids.add(job_id)

        if not job.get("title"):
            empty_title += 1

        if not job.get("company"):
            empty_company += 1

        if not job.get("location_raw"):
            empty_location += 1

        if not job.get("skills_raw"):
            empty_skills += 1

        if job.get("source") != "ITVIEC":
            invalid_source += 1

        if job.get("status") != "ACTIVE":
            invalid_status += 1

    print("\n" + "=" * 70)
    print("KET QUA KIEM TRA")
    print("=" * 70)

    print("Thieu field:", len(missing_fields))
    print("Trung job_id:", len(duplicate_ids))

    print("Job thieu title:", empty_title)
    print("Job thieu company:", empty_company)
    print("Job thieu location:", empty_location)
    print("Job thieu skills:", empty_skills)

    print("Source khong hop le:", invalid_source)
    print("Status khong ACTIVE:", invalid_status)

    print(
        "Tong job_id unique:",
        len(seen_ids)
    )

    if missing_fields:
        print("\nFIELD BI THIEU:")

        for item in missing_fields:
            print(item)

    if duplicate_ids:
        print("\nJOB ID BI TRUNG:")

        for job_id in duplicate_ids:
            print(job_id)

    print("\n" + "=" * 70)

    valid = (
        len(missing_fields) == 0
        and len(duplicate_ids) == 0
        and empty_title == 0
        and empty_company == 0
        and invalid_source == 0
        and invalid_status == 0
    )

    if valid:
        print("KET LUAN: BATCH HOP LE")
    else:
        print("KET LUAN: CAN KIEM TRA LAI")

    print("=" * 70)


if __name__ == "__main__":
    main()