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
        or "ninh kiều" in text_lower
        or "ninh kieu" in text_lower
        or "sts tower" in text_lower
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
        or "biên hòa" in text_lower
        or "bien hoa" in text_lower
        or "long thành" in text_lower
        or "long thanh" in text_lower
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

    # Quy Nhon / Binh Dinh / Gia Lai
    if (
        "quy nhơn" in text_lower
        or "quy nhon" in text_lower
        or "bình định" in text_lower
        or "binh dinh" in text_lower
        or "gia lai" in text_lower
    ):
        locations.append(
            "Gia Lai"
            if "gia lai" in text_lower
            else "Bình Định"
        )

    # Hue
    if (
        "thừa thiên huế" in text_lower
        or "thua thien hue" in text_lower
        or "tp huế" in text_lower
        or "tp. huế" in text_lower
        or "thành phố huế" in text_lower
    ):
        locations.append("Huế")

    # Bac Ninh
    if "bắc ninh" in text_lower or "bac ninh" in text_lower:
        locations.append("Bắc Ninh")

    # Khanh Hoa
    if (
        "khánh hòa" in text_lower
        or "khanh hoa" in text_lower
        or "nha trang" in text_lower
    ):
        locations.append("Khánh Hòa")

    # Ba Ria - Vung Tau
    if "vũng tàu" in text_lower or "vung tau" in text_lower:
        locations.append("Bà Rịa - Vũng Tàu")

    # Thai Nguyen
    if "thái nguyên" in text_lower or "thai nguyen" in text_lower:
        locations.append("Thái Nguyên")

    # Hung Yen
    if "hưng yên" in text_lower or "hung yen" in text_lower:
        locations.append("Hưng Yên")

    # Lam Dong
    if (
        "lâm đồng" in text_lower
        or "lam dong" in text_lower
        or "đà lạt" in text_lower
        or "da lat" in text_lower
    ):
        locations.append("Lâm Đồng")

    if not locations:
        if any(
            token in text_lower
            for token in (
                "japan",
                "osaka",
                "tokyo",
                "singapore",
                "united states",
                "usa",
                ", fl ",
                ", ca ",
                "australia",
                "germany",
                "korea",
                "malaysia",
                "thailand",
            )
        ):
            return "Quốc tế"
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

def _parse_numeric_token(token):
    cleaned = str(token).strip()
    if not cleaned:
        return None
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", cleaned):
        cleaned = cleaned.replace(".", "")
    elif re.fullmatch(r"\d{1,3}(?:,\d{3})+", cleaned):
        cleaned = cleaned.replace(",", "")
    else:
        cleaned = cleaned.replace(",", "")
    try:
        num = float(cleaned)
        return int(num) if num.is_integer() else num
    except ValueError:
        return None


def _parse_salary_from_text(salary_text, default_currency=""):
    text = clean_text(salary_text)
    if not text or not re.search(r"\d", text):
        return None, None, ""
    low = text.lower()
    is_million_unit = bool(re.search(r"\d\s*(?:m\b|m\+|mil\b|million|millions|tr\b|triệu|trieu)", low))
    has_vnd_marker = bool(re.search(r"(?:vnd|vnđ|đ\b|triệu|trieu|\btr\b)", low))
    has_usd_marker = ("$" in text) or ("usd" in low)

    raw_numbers = re.findall(r"\d+(?:[.,]\d{3})*(?:[.,]\d+)?", text)
    values = [_parse_numeric_token(tok) for tok in raw_numbers]
    values = [v for v in values if v is not None and v > 0]
    if not values:
        return None, None, ""

    multiplier = 1_000_000 if (is_million_unit and not has_usd_marker) else 1
    scaled = [int(v * multiplier) if float(v * multiplier).is_integer() else round(v * multiplier, 2) for v in values]

    if has_vnd_marker or (is_million_unit and not has_usd_marker) or any(v >= 1_000_000 for v in scaled):
        currency = "VND"
    elif has_usd_marker:
        currency = "USD"
    else:
        currency = clean_text(default_currency).upper()

    if len(scaled) >= 2 and re.search(r"[-–—~]|\bto\b|\bđến\b", low):
        lo, hi = scaled[0], scaled[1]
        if lo > hi:
            lo, hi = hi, lo
        return lo, hi, currency

    val = scaled[0]
    if re.search(r"\b(?:up\s*to|upto|tối\s*đa|max)\b", low):
        return None, val, currency
    if re.search(r"\b(?:from|từ|trên|over|min)\b|trở\s*lên|\+", low):
        return val, None, currency
    return val, val, currency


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

    if salary_min is None and salary_max is None and salary_text:
        parsed_min, parsed_max, parsed_currency = _parse_salary_from_text(
            salary_text,
            default_currency=currency,
        )
        if parsed_min is not None or parsed_max is not None:
            salary_min = parsed_min
            salary_max = parsed_max
            if parsed_currency:
                currency = parsed_currency

    salary_available = (
        salary_min is not None
        or salary_max is not None
    )

    # --------------------------------------------------------
    # Khong co salary numeric
    # --------------------------------------------------------

    if not salary_available:
        salary_text_clean = "Thỏa thuận"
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

def normalize_experience(months, raw=None, description=None):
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

    # ITviec JSON-LD emits discrete bucket code 10 for its 1-3 years tier
    # (confirmed empirically across 470 listings with 0 Intern/Fresher titles).
    if months == 10:
        desc = str(description or "")
        explicit_sub_year = bool(
            re.search(r"(?:<\s*1\s*(?:year|năm)|dưới\s*1\s*năm|0\s*[-–]\s*1\s*(?:year|năm)|6\s*(?:months?|tháng))", desc, re.I)
            and not re.search(r"(?:[1-9]\s*\+?\s*(?:years?|năm)|[2-9]\s*[-–]\s*\d+\s*(?:years?|năm))", desc, re.I)
        )
        return "< 1 năm" if explicit_sub_year else "1 - 3 năm"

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

    if any(
        keyword in text
        for keyword in [
            " director ",
            " phó giám đốc ",
            " pho giam doc ",
            " giám đốc ",
            " giam doc ",
            " vice president ",
            " vp ",
        ]
    ):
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
            " trưởng phòng ",
            " pho phong ",
            " phó phòng ",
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
            " principal ",
            " staff ",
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
            " team leader ",
            " leader ",
            " lead ",
            " trưởng nhóm ",
            " truong nhom ",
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
            " sr ",
            " chuyên viên cao cấp ",
            " chuyen vien cao cap ",
            " chuyên viên chính ",
            " chuyen vien chinh ",
            " cao cấp ",
            " cao cap ",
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
            " medior ",
            " chuyên viên ",
            " chuyen vien ",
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
                ),
                job.get("experience_raw"),
                job.get("description"),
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
