import os
import json
import random
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from crawl_support import session as retry_session, canonical_url, atomic_json
from bs4 import BeautifulSoup


BASE_URL = "https://itviec.com/it-jobs"

MAX_PAGE = int(os.environ.get("CRAWL_MAX_PAGES", "500"))

REQUEST_DELAY_SECONDS = 2

OUTPUT_DIR = Path("data/raw/itviec")


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/140.0 Safari/537.36"
    ),
    "Accept-Language": (
        "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7"
    ),
}


def current_time():
    return datetime.now(
        ZoneInfo("Asia/Ho_Chi_Minh")
    ).isoformat(timespec="seconds")


def build_page_url(page):
    return (
        f"{BASE_URL}"
        f"?page={page}"
        f"&query="
        f"&source=search_job"
    )


def extract_job_urls(html):
    soup = BeautifulSoup(
        html,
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

        if not isinstance(data, dict) or data.get("@type") != "ItemList":
            continue

        urls = []

        items = data.get(
            "itemListElement",
            []
        )

        for item in items:
            if not isinstance(item, dict):
                continue

            url = item.get("url")

            if url:
                urls.append(url)

        return urls

    raise ValueError("MISSING_ITEMLIST")


def discover_page(session, page):
    url = build_page_url(page)

    try:
        response = session.get(
            url,
            headers=HEADERS,
            timeout=20
        )

    except requests.exceptions.Timeout:
        return [], "TIMEOUT"

    except requests.exceptions.RequestException as error:
        return [], f"REQUEST_ERROR: {error}"

    if response.status_code == 403:
        return [], "HTTP_403"

    if response.status_code == 429:
        return [], "HTTP_429"

    if response.status_code != 200:
        return [], f"HTTP_{response.status_code}"

    try:
        job_urls = [canonical_url(url) for url in extract_job_urls(response.text)]
    except (ValueError, TypeError, AttributeError):
        return [], "INVALID_LISTING_STRUCTURE"

    return job_urls, None


def save_result(
    unique_urls,
    page_stats,
    failed_pages,
    crawl_time,
    complete=False
):
    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    timestamp = datetime.now(
        ZoneInfo("Asia/Ho_Chi_Minh")
    ).strftime("%Y%m%d_%H%M%S_%f")

    output_file = (
        OUTPUT_DIR
        / f"itviec_urls_{timestamp}.json"
    )

    result = {
        "source": "ITVIEC",
        "coverage_checked": complete,
        "coverage_scope": "listing_pages_at_crawl_time",
        "discovery_time": crawl_time,
        "total_pages_checked": len(page_stats),
        "total_unique_jobs": len(unique_urls),
        "page_stats": page_stats,
        "failed_pages": failed_pages,
        "job_urls": unique_urls
    }

    atomic_json(output_file, result)

    return output_file


def main():
    print("=" * 70)
    print("DISCOVER ALL ITVIEC JOB URLS")
    print("=" * 70)

    crawl_time = current_time()

    print("Discovery time:", crawl_time)
    print("Max page:", MAX_PAGE)

    session = retry_session()
    complete = False
    previous_pages = set()
    first_page_urls = None

    all_urls = []
    seen_urls = set()

    page_stats = []
    failed_pages = []

    for page in range(1, MAX_PAGE + 1):
        print(
            f"\n[{page}/{MAX_PAGE}] "
            f"Page {page}"
        )

        urls, error = discover_page(
            session,
            page
        )

        if error:
            print("FAILED:", error)

            failed_pages.append({
                "page": page,
                "error": error
            })

            if error in {
                "HTTP_403",
                "HTTP_429"
            }:
                print(
                    "Dung discovery de "
                    "tranh gui them request."
                )
                break

        else:
            fingerprint = tuple(sorted(set(urls)))
            if page == 1:
                first_page_urls = fingerprint
            if urls and fingerprint in previous_pages:
                failed_pages.append({"page": page, "error": "REPEATED_PAGE"})
                break
            previous_pages.add(fingerprint)
            new_count = 0

            for url in urls:
                if url not in seen_urls:
                    seen_urls.add(url)
                    all_urls.append(url)
                    new_count += 1

            print(
                "Job tren page:",
                len(urls)
            )

            print(
                "Job moi unique:",
                new_count
            )

            print(
                "Tong unique hien tai:",
                len(all_urls)
            )

            page_stats.append({
                "page": page,
                "job_count": len(urls),
                "new_unique_count": new_count
            })

            # Nếu gặp page rỗng thì
            # không cần đi xa hơn nữa.
            if len(urls) == 0:
                complete = True
                print(
                    "Page khong co job. "
                    "Dung discovery."
                )
                break

        if page < MAX_PAGE:
            time.sleep(
                random.uniform(
                    REQUEST_DELAY_SECONDS * 0.9,
                    REQUEST_DELAY_SECONDS * 1.6,
                )
            )

    if complete:
        # A moving first page can shift pagination while we walk it. Refuse to
        # call that crawl checked; a later retry starts from the source again.
        time.sleep(REQUEST_DELAY_SECONDS)
        check_urls, error = discover_page(session, 1)
        if error or tuple(sorted(set(check_urls))) != first_page_urls:
            complete = False
            failed_pages.append({"page": 1, "error": error or "SOURCE_CHANGED_DURING_DISCOVERY"})
    if not complete and not failed_pages:
        failed_pages.append({"page": MAX_PAGE, "error": "PAGE_LIMIT_REACHED"})
    session.close()
    output_file = save_result(
        all_urls,
        page_stats,
        failed_pages,
        crawl_time,
        complete
    )

    print("\n" + "=" * 70)
    print("KET QUA DISCOVERY")
    print("=" * 70)

    print(
        "So page thanh cong:",
        len(page_stats)
    )

    print(
        "So page that bai:",
        len(failed_pages)
    )

    print(
        "Tong job URL unique:",
        len(all_urls)
    )

    print(
        "File:",
        output_file
    )


if __name__ == "__main__":
    main()
