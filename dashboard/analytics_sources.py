"""Read-only local analytics inputs, cached by file signatures; no import-time I/O."""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]


@st.cache_data(ttl=300, max_entries=8, show_spinner=False)
def read_json(path, modified_ns, size):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def local_document(relative):
    path = ROOT / relative
    stat = path.stat()
    return read_json(str(path), stat.st_mtime_ns, stat.st_size)


def local_jobs():
    data = local_document("data/clean/itviec/current_jobs_clean.json")
    records = data.get("jobs") if isinstance(data, dict) else None
    if not isinstance(records, list):
        raise ValueError("Clean JSON không có danh sách jobs hợp lệ.")
    return pd.DataFrame(records)


def skill_values(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            return []
    if value is None or isinstance(value, (str, dict)):
        return []
    try:
        return sorted({item.strip() for item in value if isinstance(item, str) and item.strip()}, key=str.casefold)
    except TypeError:
        return []
