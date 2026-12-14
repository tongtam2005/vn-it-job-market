import requests
from bs4 import BeautifulSoup

from extract_itviec_job import (
    get_jobposting,
    extract_location,
    extract_skills,
    extract_salary,
    extract_experience,
    extract_source_job_id,
    generate_job_id,
    generate_content_hash,
)


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/140.0 Safari/537.36"
    ),
    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
}


def extract_job_from_html(html, job_url, crawl_time):
    soup = BeautifulSoup(
        html,
        "html.parser"
    )

    jobposting = get_jobposting(soup)

    if not jobposting:
        return None

    source_job_id = extract_source_job_id(job_url)

    (
        salary_text,
        salary_min,
        salary_max,
        currency,
        salary_unit
    ) = extract_salary(jobposting)

    (
        experience_raw,
        experience_months
    ) = extract_experience(jobposting)

    hiring_org = jobposting.get(
        "hiringOrganization",
        {}
    )

    if not isinstance(hiring_org, dict):
        hiring_org = {}

    job = {
        "job_id": generate_job_id(
            source_job_id,
            job_url
        ),

        "source_job_id": source_job_id,

        "title": jobposting.get(
            "title",
            ""
        ),

        "company": hiring_org.get(
            "name",
            ""
        ),

        "location_raw": extract_location(
            jobposting
        ),

        "location": "",

        "salary_text": salary_text,
        "salary_min": salary_min,
        "salary_max": salary_max,
        "currency": currency,
        "salary_unit": salary_unit,

        "skills_raw": extract_skills(
            jobposting
        ),

        "skills": [],

        "experience_raw": experience_raw,
        "experience_months": experience_months,
        "experience": "",

        "level_raw": "",
        "level": "",

        "industry": jobposting.get(
            "industry",
            ""
        ),

        "employment_type": jobposting.get(
            "employmentType",
            ""
        ),

        "benefits_raw": jobposting.get(
            "jobBenefits",
            ""
        ),

        "description": jobposting.get(
            "description",
            ""
        ),

        "posted_date": jobposting.get(
            "datePosted"
        ),

        "expired_date": jobposting.get(
            "validThrough"
        ),

        "source": "ITVIEC",

        "url": job_url,

        "first_seen": crawl_time,
        "last_seen": crawl_time,
        "crawl_time": crawl_time,

        "status": "ACTIVE",

        "content_hash": "",

        "raw_data": jobposting,

        "schema_version": "1.1"
    }

    job["content_hash"] = generate_content_hash(job)

    return job


def collect_job(session, job_url, crawl_time):
    try:
        response = session.get(
            job_url,
            headers=HEADERS,
            timeout=20
        )

    except requests.exceptions.Timeout:
        return None, "TIMEOUT"

    except requests.exceptions.RequestException as error:
        return None, f"REQUEST_ERROR: {error}"

    if response.status_code == 403:
        return None, "HTTP_403"

    if response.status_code == 429:
        return None, "HTTP_429"

    if response.status_code != 200:
        return None, f"HTTP_{response.status_code}"

    job = extract_job_from_html(
        response.text,
        job_url,
        crawl_time
    )

    if not job:
        return None, "NO_JOBPOSTING"

    return job, None
