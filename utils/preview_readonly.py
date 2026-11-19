"""Local visual QA using existing clean JSON; no AWS, account writes or job actions.
Run only on loopback: streamlit run utils/preview_readonly.py --server.address=127.0.0.1
"""
from pathlib import Path
import json
import sys
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dashboard"))
st.set_page_config(layout="wide", initial_sidebar_state="expanded")
import boto3
def blocked(*args, **kwargs):
    raise RuntimeError("AWS is disabled in the read-only local preview")
boto3.client = boto3.Session = blocked
import job_data
import job_components
import moderation_store
import user_storage
import auth
from design_system import apply_theme, brand_header
jobs = pd.DataFrame(json.loads((ROOT / "data/clean/itviec/current_jobs_clean.json").read_text(encoding="utf-8"))["jobs"])
for field in ("posted_date", "last_seen", "first_seen", "expired_date"):
    if field in jobs:
        jobs[field] = pd.to_datetime(jobs[field], errors="coerce")
skills = pd.DataFrame([{"job_id": row["job_id"], "skill": skill}
    for row in jobs.to_dict("records") for skill in row.get("skills", [])])
job_data.load_jobs = lambda: jobs.copy()
job_data.load_skills = lambda: skills.copy()
moderation_store.filter_public_jobs = lambda data: data
job_components.render_job_details = lambda data: None
user_storage.auth_config = lambda: {"backend": "secrets", "users": {}, "allow_registration": False}
auth.init_session()
apply_theme()
brand_header()
import market_dashboard
market_dashboard.render_page()
auth.render_account_sidebar()
