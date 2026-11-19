import json
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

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


LIST_URL = "https://itviec.com/it-jobs"

OUTPUT_DIR = Path("data/raw/itviec")

TEST_LIMIT = 10
REQUEST_DELAY_SECONDS = 2

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/140.0 Safari/537.36"
    ),
    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
}


def current_time():
    return datetime.now(
        ZoneInfo("Asia/Ho_Chi_Minh")
    ).isoformat(timespec="seconds")


def get_job_urls(session):
    print("Dang doc danh sach viec lam...")

    response = session.get(
        LIST_URL,
        headers=HEADERS,
        timeout=20
    )

    print("List page HTTP status:", response.status_code)

    if response.status_code == 403:
        print("ITviec tra ve 403. Dung collector.")
        return []

    if response.status_code == 429:
        print("ITviec tra ve 429. Dung collector.")
        return []

    if response.status_code != 200:
        print("Khong doc duoc trang danh sach.")
        return []

    soup = BeautifulSoup(
        response.text,
        "html.parser"
    )

    scripts = soup.find_all(
        "script",
        attrs={"type": "application/ld+json"}
    )

    for script in scripts:
        if not script.string:
            continue

        try:
            data = json.loads(script.string)
        except json.JSONDecodeError:
            continue

        if data.get("@type") != "ItemList":
            continue

        items = data.get("itemListElement", [])

        urls = []

        for item in items:
            if not isinstance(item, dict):
                continue

            url = item.get("url")

            if url:
                urls.append(url)

        return urls

    return []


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


def save_result(jobs, failed, crawl_time):
    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    timestamp = datetime.now(
        ZoneInfo("Asia/Ho_Chi_Minh")
    ).strftime("%Y%m%d_%H%M%S")

    output_file = (
        OUTPUT_DIR
        / f"itviec_{timestamp}.json"
    )

    result = {
        "source": "ITVIEC",
        "crawl_time": crawl_time,
        "success_count": len(jobs),
        "failed_count": len(failed),
        "jobs": jobs,
        "failed": failed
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


def main():
    print("=" * 70)
    print("ITVIEC TEST COLLECTOR")
    print("=" * 70)

    crawl_time = current_time()

    print("Crawl time:", crawl_time)

    session = requests.Session()

    job_urls = get_job_urls(session)

    print("Tong URL tim thay:", len(job_urls))

    test_urls = job_urls[:TEST_LIMIT]

    print("So job se test:", len(test_urls))

    jobs = []
    failed = []

    for index, job_url in enumerate(
        test_urls,
        start=1
    ):
        print(f"\n[{index}/{len(test_urls)}]")
        print(job_url)

        job, error = collect_job(
            session,
            job_url,
            crawl_time
        )

        if error:
            print("FAILED:", error)

            failed.append({
                "url": job_url,
                "error": error
            })

            if error in {
                "HTTP_403",
                "HTTP_429"
            }:
                print(
                    "Dung collector de tranh gui them request."
                )
                break

        else:
            jobs.append(job)

            print("OK:", job["title"])
            print("Company:", job["company"])
            print("Skills:", job["skills_raw"])

        if index < len(test_urls):
            time.sleep(REQUEST_DELAY_SECONDS)

    output_file = save_result(
        jobs,
        failed,
        crawl_time
    )

    print("\n" + "=" * 70)
    print("KET QUA")
    print("=" * 70)

    print("Thanh cong:", len(jobs))
    print("That bai:", len(failed))
    print("File:", output_file)


if __name__ == "__main__":
    main()