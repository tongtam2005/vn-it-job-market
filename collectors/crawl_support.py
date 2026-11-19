"""Bounded network retries and durable per-discovery URL checkpoints."""
import hashlib
import json
import os
from pathlib import Path
import time
from urllib.parse import urlsplit, urlunsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


def session():
    result = requests.Session()
    # Respect blocking/rate-limit responses: caller stops, never retry 403/429.
    retry = Retry(total=2, connect=2, read=2, status=2, backoff_factor=2,
                  status_forcelist=(500, 502, 503, 504), allowed_methods=("GET",),
                  respect_retry_after_header=False, raise_on_status=False)
    result.mount("https://", HTTPAdapter(max_retries=retry))
    return result


def canonical_url(url):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc != "itviec.com" or not parts.path.startswith("/it-jobs/"):
        raise ValueError("Unexpected job URL")
    return urlunsplit(("https", "itviec.com", parts.path.rstrip("/"), "", ""))


def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


class URLCheckpoint:
    def __init__(self, discovery, root="data/control/crawl", clock=time.time):
        self.clock = clock
        self.digest = hashlib.sha256(Path(discovery).read_bytes()).hexdigest()
        self.path = Path(root) / (self.digest + ".json")
        self.data = {"jobs": {}, "errors": {}}
        if self.path.exists():
            self.data = json.loads(self.path.read_text(encoding="utf-8"))

    def get(self, url):
        entry = self.data["jobs"].get(url)
        if entry and 0 <= self.clock() - entry["at"] <= 6 * 3600:
            return entry["job"]
        return None

    def record(self, url, job, error=None):
        if job:
            self.data["jobs"][url] = {"at": self.clock(), "job": job}
            self.data["errors"].pop(url, None)
        else:
            self.data["errors"][url] = {"at": self.clock(), "error": error}
        atomic_json(self.path, self.data)
