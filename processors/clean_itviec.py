import os
import json
import re
from pathlib import Path


# ============================================================
# PATH
# ============================================================

INPUT_FILE = Path(
    "data/current/itviec/current_jobs.json"
)

OUTPUT_DIR = Path(
    "data/clean/itviec"
)

OUTPUT_FILE = (
    OUTPUT_DIR
    / "current_jobs_clean.json"
)


# ============================================================
# CLEAN TEXT
# ============================================================

if os.environ.get("PIPELINE_DATA_ROOT"):
    data_root = Path(os.environ["PIPELINE_DATA_ROOT"])
    INPUT_FILE = data_root / INPUT_FILE.relative_to("data")
    OUTPUT_DIR = data_root / OUTPUT_DIR.relative_to("data")
    OUTPUT_FILE = OUTPUT_DIR / OUTPUT_FILE.name


def clean_text(value):
    if value is None:
        return ""

    return " ".join(
        str(value).split()
    ).strip()


# ============================================================
# LOCATION
# ============================================================

def normalize_location(location_raw):
    text = clean_text(
        location_raw
    )

    text_lower = (
        text.lower()
    )

    locations = []

    # Ha Noi
    if (
        "hà nội" in text_lower
        or "ha noi" in text_lower
        or "hanoi" in text_lower
    ):
        locations.append(
            "Hà Nội"
        )

    # Ho Chi Minh
    if (
        "hồ chí minh" in text_lower
        or "ho chi minh" in text_lower
        or "tp hcm" in text_lower
        or "tp.hcm" in text_lower
        or "hcm" in text_lower
        or "sài gòn" in text_lower
        or "sai gon" in text_lower
    ):
        locations.append(
            "Hồ Chí Minh"
        )

    # Da Nang
    if (
        "đà nẵng" in text_lower
        or "da nang" in text_lower
        or "danang" in text_lower
    ):
        locations.append(
            "Đà Nẵng"
        )

    # Can Tho
    if (
        "cần thơ" in text_lower
        or "can tho" in text_lower
    ):
        locations.append(
            "Cần Thơ"
        )

    # Hai Phong
    if (
        "hải phòng" in text_lower
        or "hai phong" in text_lower
    ):
        locations.append(
            "Hải Phòng"
        )

    # Binh Duong
    if (
        "bình dương" in text_lower
        or "binh duong" in text_lower
    ):
        locations.append(
            "Bình Dương"
        )

    # Dong Nai
    if (
        "đồng nai" in text_lower
        or "dong nai" in text_lower
    ):
        locations.append(
            "Đồng Nai"
        )

    # Ha Tinh
    if (
        "hà tĩnh" in text_lower
        or "ha tinh" in text_lower
    ):
        locations.append(
            "Hà Tĩnh"
        )

    # Quang Ngai
    if (
        "quảng ngãi" in text_lower
        or "quang ngai" in text_lower
    ):
        locations.append(
            "Quảng Ngãi"
        )

    if not locations:
        return "Khác"

    # Loai trung lap
    locations = list(
        dict.fromkeys(
            locations
        )
    )

    return " | ".join(
        locations
    )


# ============================================================
# SALARY
# ============================================================

def normalize_salary(job):
    salary_text = clean_text(
        job.get(
            "salary_text"
        )
    )

    salary_min = job.get(
        "salary_min"
    )

    salary_max = job.get(
        "salary_max"
    )

    currency = clean_text(
        job.get(
            "currency"
        )
    )

    salary_unit = clean_text(
        job.get(
            "salary_unit"
        )
    )

    salary_available = (
        salary_min is not None
        or salary_max is not None
    )

    # --------------------------------------------------------
    # Khong co salary numeric
    # --------------------------------------------------------

    if not salary_available:

        normalized_text = (
            salary_text
            .lower()
            .replace(
                "’",
                "'"
            )
        )

        hidden_values = {
            "",
            "you'll love it",
            "you will love it"
        }

        if normalized_text in hidden_values:

            salary_text_clean = (
                "Không công khai"
            )

        else:

            salary_text_clean = (
                salary_text
            )

        # Neu khong co salary numeric
        # thi currency khong dung cho analytics
        currency_clean = ""

    # --------------------------------------------------------
    # Co salary numeric
    # --------------------------------------------------------

    else:

        salary_text_clean = (
            salary_text
        )

        currency_clean = (
            currency
        )

    return {
        "salary_text":
            salary_text_clean,

        "salary_min":
            salary_min,

        "salary_max":
            salary_max,

        "currency":
            currency_clean,

        "salary_unit":
            salary_unit,

        "salary_available":
            salary_available
    }


# ============================================================
# EXPERIENCE
# ============================================================

def normalize_experience(months, raw=None):
    if months is None and isinstance(raw, str):
        if " ".join(raw.casefold().split()).rstrip(".!:") in {
            "no requirements", "no experience required", "no experience required for this role",
            "không yêu cầu", "không yêu cầu kinh nghiệm",
        }:
            return "Không yêu cầu"
    if months is None:
        return "Không xác định"

    try:
        months = int(
            months
        )

    except (
        TypeError,
        ValueError
    ):
        return "Không xác định"

    if months <= 0:
        return "Không yêu cầu"

    if months < 12:
        return "< 1 năm"

    if months < 36:
        return "1 - 3 năm"

    if months < 60:
        return "3 - 5 năm"

    return "5+ năm"


# ============================================================
# LEVEL
# ============================================================

def normalize_level(title, level_raw=None):
    """Infer an English level from title, then explicit source level if needed."""
    title_lower = clean_text(
        title
    ).lower()

    # --------------------------------------------------------
    # Chuan hoa ky tu de bat:
    #
    # Mid/Sr
    # Sr/Expert
    # Senior-Lead
    # ...
    # --------------------------------------------------------

    # Include brackets, colons, unicode dashes and other separators without
    # matching level words inside unrelated words such as "directory".
    normalized = re.sub(r"[\W_]+", " ", title_lower)

    normalized = " ".join(
        normalized.split()
    )

    text = (
        f" {normalized} "
    )

    # --------------------------------------------------------
    # EXECUTIVE
    # --------------------------------------------------------

    if any(
        keyword in text
        for keyword in [
            " chief technology officer ",
            " cto ",
            " chief architect ",
            " executive "
        ]
    ):
        return "Executive"

    if " director " in text:
        return "Director"

    # --------------------------------------------------------
    # HEAD
    # --------------------------------------------------------

    if any(
        keyword in text
        for keyword in [
            " head of ",
            " deputy head ",
            " head ",
            " truong phong ",
            " trưởng phòng "
        ]
    ):
        return "Head"

    # --------------------------------------------------------
    # MANAGER
    # --------------------------------------------------------

    if any(
        keyword in text
        for keyword in [
            " engineering manager ",
            " project manager ",
            " product manager ",
            " program manager ",
            " manager "
        ]
    ):
        return "Manager"

    # --------------------------------------------------------
    # PRINCIPAL
    # --------------------------------------------------------

    if any(
        keyword in text
        for keyword in [
            " principal "
        ]
    ):
        return "Principal"

    if " architect " in text:
        return "Architect"

    # --------------------------------------------------------
    # EXPERT
    # --------------------------------------------------------

    if any(
        keyword in text
        for keyword in [
            " expert ",
            " chuyen gia ",
            " chuyên gia "
        ]
    ):
        return "Expert"

    # --------------------------------------------------------
    # LEAD
    # --------------------------------------------------------

    if any(
        keyword in text
        for keyword in [
            " team lead ",
            " tech lead ",
            " technical lead ",
            " leader ",
            " lead "
        ]
    ):
        return "Lead"

    # --------------------------------------------------------
    # SENIOR
    #
    # Bat duoc:
    # Senior
    # Sr
    # Mid/Sr
    # Sr/Expert
    # --------------------------------------------------------

    if any(
        keyword in text
        for keyword in [
            " senior ",
            " sr "
        ]
    ):
        return "Senior"

    # --------------------------------------------------------
    # MIDDLE
    # --------------------------------------------------------

    if any(
        keyword in text
        for keyword in [
            " middle ",
            " mid ",
            " intermediate ",
            " medior "
        ]
    ):
        return "Middle"

    # --------------------------------------------------------
    # JUNIOR
    # --------------------------------------------------------

    if any(
        keyword in text
        for keyword in [
            " junior ",
            " jr ",
            " associate "
        ]
    ):
        return "Junior"

    # --------------------------------------------------------
    # FRESHER
    # --------------------------------------------------------

    if " fresher " in text:
        return "Fresher"

    # --------------------------------------------------------
    # INTERN
    # --------------------------------------------------------

    if any(
        keyword in text
        for keyword in [
            " intern ",
            " internship ",
            " trainee ",
            " thuc tap sinh ",
            " thực tập sinh "
        ]
    ):
        return "Intern"

    # --------------------------------------------------------
    # ALL LEVELS
    # --------------------------------------------------------

    if any(
        keyword in text
        for keyword in [
            " all level ",
            " all levels "
        ]
    ):
        return "All levels"

    # Never guess a level from years of experience or from arbitrary keywords
    # in a long description. Keep the original title rules authoritative.
    if isinstance(level_raw, str) and level_raw.strip():
        return normalize_level(level_raw)
    return "Không xác định"


# ============================================================
# EMPLOYMENT TYPE
# ============================================================

def normalize_employment_type(value):
    text = clean_text(
        value
    ).upper()

    mapping = {
        "FULL_TIME":
            "Full-time",

        "PART_TIME":
            "Part-time",

        "CONTRACT":
            "Contract",

        "CONTRACTOR":
            "Contract",

        "TEMPORARY":
            "Temporary",

        "INTERN":
            "Internship",

        "INTERNSHIP":
            "Internship"
    }

    return mapping.get(
        text,
        clean_text(value)
        or "Không xác định"
    )


# ============================================================
# SKILLS
# ============================================================

def normalize_skills(skills):
    if not isinstance(
        skills,
        list
    ):
        return []

    result = []

    seen = set()

    for skill in skills:

        skill = clean_text(
            skill
        )

        if not skill:
            continue

        key = (
            skill.lower()
        )

        if key in seen:
            continue

        seen.add(
            key
        )

        result.append(
            skill
        )

    return result


# ============================================================
# CLEAN ONE JOB
# ============================================================

def clean_job(job):
    salary = normalize_salary(
        job
    )

    cleaned = {
        # ----------------------------------------------------
        # ID
        # ----------------------------------------------------

        "job_id":
            job.get(
                "job_id"
            ),

        "source_job_id":
            job.get(
                "source_job_id"
            ),

        # ----------------------------------------------------
        # BASIC INFO
        # ----------------------------------------------------

        "title":
            clean_text(
                job.get(
                    "title"
                )
            ),

        "company":
            clean_text(
                job.get(
                    "company"
                )
            ),

        # ----------------------------------------------------
        # LOCATION
        # ----------------------------------------------------

        "location":
            normalize_location(
                job.get(
                    "location_raw"
                )
            ),

        # ----------------------------------------------------
        # SALARY
        # ----------------------------------------------------

        "salary_text":
            salary[
                "salary_text"
            ],

        "salary_min":
            salary[
                "salary_min"
            ],

        "salary_max":
            salary[
                "salary_max"
            ],

        "currency":
            salary[
                "currency"
            ],

        "salary_unit":
            salary[
                "salary_unit"
            ],

        "salary_available":
            salary[
                "salary_available"
            ],

        # ----------------------------------------------------
        # SKILLS
        # ----------------------------------------------------

        "skills":
            normalize_skills(
                job.get(
                    "skills_raw",
                    []
                )
            ),

        # ----------------------------------------------------
        # EXPERIENCE
        # ----------------------------------------------------

        "experience_months":
            job.get(
                "experience_months"
            ),

        "experience":
            normalize_experience(
                job.get(
                    "experience_months"
                ), job.get("experience_raw")
            ),

        # ----------------------------------------------------
        # LEVEL
        # ----------------------------------------------------

        "level":
            normalize_level(
                job.get(
                    "title"
                ),
                job.get("level_raw")
            ),

        # ----------------------------------------------------
        # EMPLOYMENT
        # ----------------------------------------------------

        "employment_type":
            normalize_employment_type(
                job.get(
                    "employment_type"
                )
            ),

        # ----------------------------------------------------
        # INDUSTRY
        # ----------------------------------------------------

        "industry":
            clean_text(
                job.get(
                    "industry"
                )
            ),

        # ----------------------------------------------------
        # DATE
        # ----------------------------------------------------

        "posted_date":
            job.get(
                "posted_date"
            ),

        "expired_date":
            job.get(
                "expired_date"
            ),

        # ----------------------------------------------------
        # TRACKING
        # ----------------------------------------------------

        "first_seen":
            job.get(
                "first_seen"
            ),

        "last_seen":
            job.get(
                "last_seen"
            ),

        "status":
            job.get(
                "status",
                "ACTIVE"
            ),

        # ----------------------------------------------------
        # SOURCE
        # ----------------------------------------------------

        "source":
            job.get(
                "source",
                "itviec"
            ),

        "url":
            job.get(
                "url"
            )
    }

    return cleaned


# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 70)
    print("CLEAN ITVIEC CURRENT")
    print("=" * 70)

    # --------------------------------------------------------
    # Check input
    # --------------------------------------------------------

    if not INPUT_FILE.exists():

        print(
            "Khong tim thay:",
            INPUT_FILE
        )

        return

    # --------------------------------------------------------
    # Load current
    # --------------------------------------------------------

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

    # --------------------------------------------------------
    # Clean
    # --------------------------------------------------------

    clean_jobs = [
        clean_job(job)
        for job in jobs
    ]

    # --------------------------------------------------------
    # Save
    # --------------------------------------------------------

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    output_data = {
        "source":
            "itviec",

        "job_count":
            len(clean_jobs),

        "jobs":
            clean_jobs
    }

    OUTPUT_FILE.write_text(
        json.dumps(
            output_data,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    # --------------------------------------------------------
    # Result
    # --------------------------------------------------------

    print(
        "Output jobs:",
        len(clean_jobs)
    )

    print(
        "File:",
        OUTPUT_FILE
    )

    print()
    print("=" * 70)

    if len(clean_jobs) == len(jobs):

        print(
            "KET LUAN: CLEAN THANH CONG"
        )

    else:

        print(
            "KET LUAN: CAN KIEM TRA"
        )

    print("=" * 70)


if __name__ == "__main__":
    main()
