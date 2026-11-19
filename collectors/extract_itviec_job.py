import hashlib
import json
from pathlib import Path
from urllib.parse import urlparse, unquote

from bs4 import BeautifulSoup


# ============================================================
# TIM JOBPOSTING TRONG JSON-LD
# ============================================================

def get_jobposting(soup):
    scripts = soup.find_all(
        "script",
        attrs={"type": "application/ld+json"}
    )

    for script in scripts:
        text = script.string

        if not text:
            continue

        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            continue

        # JSON-LD dang dictionary
        if isinstance(data, dict):

            if data.get("@type") == "JobPosting":
                return data

            graph = data.get("@graph")

            if isinstance(graph, list):
                for item in graph:
                    if (
                        isinstance(item, dict)
                        and item.get("@type")
                        == "JobPosting"
                    ):
                        return item

        # JSON-LD dang list
        elif isinstance(data, list):

            for item in data:
                if (
                    isinstance(item, dict)
                    and item.get("@type")
                    == "JobPosting"
                ):
                    return item

    return None


# ============================================================
# LOCATION
# ============================================================

def extract_location(jobposting):
    locations = jobposting.get(
        "jobLocation"
    )

    if not locations:
        return ""

    if isinstance(locations, dict):
        locations = [locations]

    if not isinstance(locations, list):
        return str(locations)

    result = []

    for location in locations:

        if not isinstance(location, dict):
            continue

        address = location.get(
            "address",
            {}
        )

        if not isinstance(address, dict):
            continue

        parts = []

        street = address.get(
            "streetAddress"
        )

        locality = address.get(
            "addressLocality"
        )

        region = address.get(
            "addressRegion"
        )

        country = address.get(
            "addressCountry"
        )

        if isinstance(country, dict):
            country = (
                country.get("name")
                or country.get("@id")
            )

        for value in [
            street,
            locality,
            region,
            country
        ]:
            if (
                value is not None
                and str(value).strip()
            ):
                value = str(
                    value
                ).strip()

                if value not in parts:
                    parts.append(
                        value
                    )

        if parts:
            result.append(
                ", ".join(parts)
            )

    return " | ".join(result)


# ============================================================
# SKILLS
# ============================================================

def extract_skills(jobposting):
    skills = jobposting.get(
        "skills"
    )

    if not skills:
        return []

    if isinstance(skills, list):

        result = []

        for skill in skills:
            skill = str(
                skill
            ).strip()

            if skill:
                result.append(
                    skill
                )

        return result

    if isinstance(skills, str):

        return [
            skill.strip()
            for skill
            in skills.split(",")
            if skill.strip()
        ]

    return [
        str(skills).strip()
    ]


# ============================================================
# NUMBER HELPER
# ============================================================

def to_number(value):
    if value is None:
        return None

    if isinstance(
        value,
        bool
    ):
        return None

    if isinstance(
        value,
        (int, float)
    ):
        return value

    if isinstance(
        value,
        str
    ):
        text = (
            value
            .strip()
            .replace(",", "")
        )

        try:
            number = float(text)

            if number.is_integer():
                return int(number)

            return number

        except ValueError:
            return None

    return None


# ============================================================
# SALARY
# ============================================================

def extract_salary(jobposting):
    salary_text = ""

    salary_min = None
    salary_max = None

    currency = ""
    salary_unit = ""

    base_salary = jobposting.get(
        "baseSalary"
    )

    if not base_salary:
        return (
            salary_text,
            salary_min,
            salary_max,
            currency,
            salary_unit
        )

    # Neu la list thi lay phan tu dau
    if isinstance(
        base_salary,
        list
    ):

        if not base_salary:
            return (
                salary_text,
                salary_min,
                salary_max,
                currency,
                salary_unit
            )

        base_salary = (
            base_salary[0]
        )

    if not isinstance(
        base_salary,
        dict
    ):
        salary_text = str(
            base_salary
        )

        return (
            salary_text,
            salary_min,
            salary_max,
            currency,
            salary_unit
        )

    currency = (
        base_salary.get(
            "currency"
        )
        or ""
    )

    value = base_salary.get(
        "value"
    )

    # --------------------------------------------------------
    # value la dictionary
    # --------------------------------------------------------

    if isinstance(
        value,
        dict
    ):

        salary_unit = (
            value.get(
                "unitText"
            )
            or ""
        )

        min_value = value.get(
            "minValue"
        )

        max_value = value.get(
            "maxValue"
        )

        direct_value = value.get(
            "value"
        )

        salary_min = to_number(
            min_value
        )

        salary_max = to_number(
            max_value
        )

        # Vi du:
        # "You'll love it"
        #
        # Khong ep thanh number.

        if direct_value is not None:

            salary_text = str(
                direct_value
            ).strip()

            numeric_value = (
                to_number(
                    direct_value
                )
            )

            if (
                numeric_value is not None
                and salary_min is None
                and salary_max is None
            ):
                salary_min = (
                    numeric_value
                )

                salary_max = (
                    numeric_value
                )

        # Neu khong co salary text,
        # nhung co min/max thi tao text.

        if (
            not salary_text
            and (
                min_value is not None
                or max_value is not None
            )
        ):

            if (
                min_value is not None
                and max_value is not None
            ):
                salary_text = (
                    f"{min_value} - "
                    f"{max_value}"
                )

            elif min_value is not None:
                salary_text = str(
                    min_value
                )

            elif max_value is not None:
                salary_text = str(
                    max_value
                )

    # --------------------------------------------------------
    # value la string / number
    # --------------------------------------------------------

    elif value is not None:

        salary_text = str(
            value
        ).strip()

        numeric_value = (
            to_number(
                value
            )
        )

        if numeric_value is not None:
            salary_min = (
                numeric_value
            )

            salary_max = (
                numeric_value
            )

    return (
        salary_text,
        salary_min,
        salary_max,
        currency,
        salary_unit
    )


# ============================================================
# EXPERIENCE
# ============================================================

def extract_experience(jobposting):
    experience = jobposting.get(
        "experienceRequirements"
    )

    if experience is None:
        return "", None

    # --------------------------------------------------------
    # String
    # --------------------------------------------------------

    if isinstance(
        experience,
        str
    ):
        text = experience.strip()
        no_requirement = " ".join(text.casefold().split()).rstrip(".!:") in {
            "no requirements", "no experience required", "no experience required for this role",
            "không yêu cầu", "không yêu cầu kinh nghiệm",
        }
        return (
            text,
            0 if no_requirement else None
        )

    # --------------------------------------------------------
    # Dictionary
    # --------------------------------------------------------

    if isinstance(
        experience,
        dict
    ):

        raw = json.dumps(
            experience,
            ensure_ascii=False
        )

        months = experience.get(
            "monthsOfExperience"
        )

        months_number = to_number(
            months
        )

        if months_number is not None:
            months_number = int(
                months_number
            )

        return (
            raw,
            months_number
        )

    # --------------------------------------------------------
    # Kieu khac
    # --------------------------------------------------------

    return (
        str(experience),
        None
    )


# ============================================================
# SOURCE JOB ID
#
# CU:
#   3631
#
# MOI:
#   sap-abap-cloud-rap-technical-consultant-
#   lg-cns-viet-nam-3631
#
# Full slug hien tai la duy nhat tren 643 job.
# ============================================================

def extract_source_job_id(job_url):
    if not job_url:
        return None

    parsed = urlparse(
        job_url
    )

    path = (
        parsed.path
        .rstrip("/")
    )

    if not path:
        return None

    slug = path.split("/")[-1]

    slug = unquote(
        slug
    ).strip()

    if not slug:
        return None

    return slug


# ============================================================
# GENERATE JOB ID
#
# Dung SHA256 cua full source_job_id.
#
# Vi du:
#
# source_job_id =
# sap-abap-cloud-rap-technical-consultant-
# lg-cns-viet-nam-3631
#
# job_id =
# itviec_<24 ky tu hash>
#
# Khong con dung 4 so cuoi.
# ============================================================

def generate_job_id(
    source_job_id,
    job_url
):
    identity = (
        source_job_id
        or job_url
        or ""
    ).strip()

    if not identity:
        raise ValueError(
            "Khong the tao job_id "
            "vi thieu source_job_id "
            "va job_url."
        )

    digest = hashlib.sha256(
        identity.encode(
            "utf-8"
        )
    ).hexdigest()

    # 24 hex chars = 96 bits.
    # Du cho quy mo du an nay.

    return (
        "itviec_"
        + digest[:24]
    )


# ============================================================
# CONTENT HASH
#
# Dung de luu vet noi dung job.
# ============================================================

def generate_content_hash(job):
    important_data = {

        "title":
            job.get("title"),

        "company":
            job.get("company"),

        "location_raw":
            job.get(
                "location_raw"
            ),

        "salary_text":
            job.get(
                "salary_text"
            ),

        "salary_min":
            job.get(
                "salary_min"
            ),

        "salary_max":
            job.get(
                "salary_max"
            ),

        "currency":
            job.get(
                "currency"
            ),

        "salary_unit":
            job.get(
                "salary_unit"
            ),

        "skills_raw":
            job.get(
                "skills_raw"
            ),

        "experience_raw":
            job.get(
                "experience_raw"
            ),

        "experience_months":
            job.get(
                "experience_months"
            ),

        "level_raw":
            job.get(
                "level_raw"
            ),

        "industry":
            job.get(
                "industry"
            ),

        "employment_type":
            job.get(
                "employment_type"
            ),

        "description":
            job.get(
                "description"
            ),

        "posted_date":
            job.get(
                "posted_date"
            ),

        "expired_date":
            job.get(
                "expired_date"
            )
    }

    text = json.dumps(
        important_data,
        ensure_ascii=False,
        sort_keys=True,
        separators=(
            ",",
            ":"
        )
    )

    return hashlib.sha256(
        text.encode(
            "utf-8"
        )
    ).hexdigest()


# ============================================================
# TEST LOCAL BANG HTML DA LUU
# ============================================================

def main():
    print("=" * 70)
    print("TEST EXTRACT ITVIEC JOB ID")
    print("=" * 70)

    html_file = Path(
        "collectors/itviec_job_sample.html"
    )

    if not html_file.exists():
        print(
            "Khong tim thay:",
            html_file
        )
        return

    html = html_file.read_text(
        encoding="utf-8",
        errors="ignore"
    )

    soup = BeautifulSoup(
        html,
        "html.parser"
    )

    canonical = soup.find(
        "link",
        rel="canonical"
    )

    if not canonical:
        print(
            "Khong tim thay canonical URL."
        )
        return

    job_url = canonical.get(
        "href"
    )

    source_job_id = (
        extract_source_job_id(
            job_url
        )
    )

    job_id = generate_job_id(
        source_job_id,
        job_url
    )

    jobposting = (
        get_jobposting(
            soup
        )
    )

    print(
        "URL:",
        job_url
    )

    print()
    print(
        "Source job ID:"
    )

    print(
        source_job_id
    )

    print()
    print(
        "System job ID:"
    )

    print(
        job_id
    )

    print()

    if jobposting:
        print(
            "Title:",
            jobposting.get(
                "title"
            )
        )

        print(
            "Company:",
            (
                jobposting
                .get(
                    "hiringOrganization",
                    {}
                )
                .get(
                    "name"
                )
                if isinstance(
                    jobposting.get(
                        "hiringOrganization"
                    ),
                    dict
                )
                else ""
            )
        )

    print()
    print("=" * 70)

    if (
        source_job_id
        and source_job_id
        != "3631"
    ):
        print(
            "KET LUAN: JOB ID MOI HOAT DONG"
        )
    else:
        print(
            "KET LUAN: CAN KIEM TRA LAI"
        )

    print("=" * 70)


if __name__ == "__main__":
    main()
