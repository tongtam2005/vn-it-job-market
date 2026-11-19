import os
import json
from datetime import date, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq


INPUT_FILE = Path(
    "data/clean/itviec/current_jobs_clean.json"
)

OUTPUT_DIR = Path(
    "data/analytics/itviec"
)

OUTPUT_FILE = (
    OUTPUT_DIR
    / "current_jobs.parquet"
)


if os.environ.get("PIPELINE_DATA_ROOT"):
    data_root = Path(os.environ["PIPELINE_DATA_ROOT"])
    INPUT_FILE = data_root / INPUT_FILE.relative_to("data")
    OUTPUT_DIR = data_root / OUTPUT_DIR.relative_to("data")
    OUTPUT_FILE = OUTPUT_DIR / OUTPUT_FILE.name


def parse_date(value):
    if not value:
        return None

    try:
        return date.fromisoformat(
            str(value)[:10]
        )
    except ValueError:
        return None


def parse_timestamp(value):
    if not value:
        return None

    text = str(value).strip()

    if text.endswith("Z"):
        text = (
            text[:-1]
            + "+00:00"
        )

    try:
        return datetime.fromisoformat(
            text
        )
    except ValueError:
        return None


def prepare_job(job):
    return {
        "job_id":
            job.get("job_id"),

        "source_job_id":
            job.get("source_job_id"),

        "title":
            job.get("title"),

        "company":
            job.get("company"),

        "location":
            job.get("location"),

        "salary_text":
            job.get("salary_text"),

        "salary_min":
            job.get("salary_min"),

        "salary_max":
            job.get("salary_max"),

        "currency":
            job.get("currency"),

        "salary_unit":
            job.get("salary_unit"),

        "salary_available":
            job.get("salary_available"),

        "skills":
            job.get(
                "skills",
                []
            ),

        "experience_months":
            job.get("experience_months"),

        "experience":
            job.get("experience"),

        "level":
            job.get("level"),

        "employment_type":
            job.get("employment_type"),

        "industry":
            job.get("industry"),

        "posted_date":
            parse_date(
                job.get("posted_date")
            ),

        "expired_date":
            parse_date(
                job.get("expired_date")
            ),

        "first_seen":
            parse_timestamp(
                job.get("first_seen")
            ),

        "last_seen":
            parse_timestamp(
                job.get("last_seen")
            ),

        "status":
            job.get("status"),

        "source":
            job.get("source"),

        "url":
            job.get("url")
    }


SCHEMA = pa.schema([
    (
        "job_id",
        pa.string()
    ),
    (
        "source_job_id",
        pa.string()
    ),
    (
        "title",
        pa.string()
    ),
    (
        "company",
        pa.string()
    ),
    (
        "location",
        pa.string()
    ),
    (
        "salary_text",
        pa.string()
    ),
    (
        "salary_min",
        pa.float64()
    ),
    (
        "salary_max",
        pa.float64()
    ),
    (
        "currency",
        pa.string()
    ),
    (
        "salary_unit",
        pa.string()
    ),
    (
        "salary_available",
        pa.bool_()
    ),
    (
        "skills",
        pa.list_(
            pa.string()
        )
    ),
    (
        "experience_months",
        pa.int64()
    ),
    (
        "experience",
        pa.string()
    ),
    (
        "level",
        pa.string()
    ),
    (
        "employment_type",
        pa.string()
    ),
    (
        "industry",
        pa.string()
    ),
    (
        "posted_date",
        pa.date32()
    ),
    (
        "expired_date",
        pa.date32()
    ),
    (
        "first_seen",
        pa.timestamp(
            "ms",
            tz="UTC"
        )
    ),
    (
        "last_seen",
        pa.timestamp(
            "ms",
            tz="UTC"
        )
    ),
    (
        "status",
        pa.string()
    ),
    (
        "source",
        pa.string()
    ),
    (
        "url",
        pa.string()
    )
])


def main():
    print("=" * 70)
    print("EXPORT ITVIEC TO PARQUET")
    print("=" * 70)

    if not INPUT_FILE.exists():
        print(
            "Khong tim thay:",
            INPUT_FILE
        )
        return

    data = json.loads(
        INPUT_FILE.read_text(
            encoding="utf-8"
        )
    )

    jobs = data.get(
        "jobs",
        []
    )

    print(
        "Input jobs:",
        len(jobs)
    )

    rows = [
        prepare_job(job)
        for job in jobs
    ]

    table = pa.Table.from_pylist(
        rows,
        schema=SCHEMA
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    pq.write_table(
        table,
        OUTPUT_FILE,
        compression="snappy"
    )

    print(
        "Rows:",
        table.num_rows
    )

    print(
        "Columns:",
        table.num_columns
    )

    print(
        "File:",
        OUTPUT_FILE
    )

    print(
        "Size:",
        round(
            OUTPUT_FILE.stat().st_size
            / 1024,
            2
        ),
        "KB"
    )

    print()
    print("=" * 70)

    if table.num_rows == len(jobs):
        print(
            "KET LUAN: PARQUET THANH CONG"
        )
    else:
        print(
            "KET LUAN: CAN KIEM TRA"
        )

    print("=" * 70)


if __name__ == "__main__":
    main()
