"""Shared Athena readers. Moderation never rewrites source data or Parquet."""
import os
import time
import pandas as pd
import streamlit as st
from core.core_time_vietnam_convert import vietnam_timestamps
from moderation.moderation_backend_config import moderation_settings
from core.core_aws_client_cache import get_client
from core.core_render_request_cache import profiled

AWS_REGION = "ap-southeast-1"
ATHENA_DATABASE = "vn_it_job_market"
ATHENA_OUTPUT = (
    "s3://vn-it-job-market-data-381924757765-ap-southeast-1-an/"
    "control/athena-results/"
)

os.environ.setdefault("AWS_REGION", AWS_REGION)
os.environ.setdefault("AWS_DEFAULT_REGION", AWS_REGION)


def get_athena_client():
    return get_client("athena", AWS_REGION)


@profiled("read.athena_query")
def run_athena_query(sql, timeout=90):
    client = get_athena_client()
    response = client.start_query_execution(
        QueryString=sql,
        QueryExecutionContext={"Database": ATHENA_DATABASE},
        ResultConfiguration={"OutputLocation": ATHENA_OUTPUT},
    )
    query_id = response["QueryExecutionId"]

    deadline = time.monotonic() + timeout
    interval = 0.6
    while True:
        if time.monotonic() >= deadline:
            try:
                client.stop_query_execution(QueryExecutionId=query_id)
            except Exception:
                pass
            raise TimeoutError("Truy vấn Athena quá thời gian cho phép. Vui lòng thử lại.")
        result = client.get_query_execution(QueryExecutionId=query_id)
        status = result["QueryExecution"]["Status"]["State"]
        if status == "SUCCEEDED":
            break
        if status in ("FAILED", "CANCELLED"):
            reason = result["QueryExecution"]["Status"].get(
                "StateChangeReason", "Unknown error"
            )
            raise RuntimeError(reason)
        time.sleep(min(interval, max(0, deadline - time.monotonic())))
        interval = min(interval * 1.5, 2.0) 

    paginator = client.get_paginator("get_query_results")
    pages = paginator.paginate(QueryExecutionId=query_id)
    columns = None
    rows = []

    for page in pages:
        if time.monotonic() >= deadline:
            raise TimeoutError("Đọc kết quả Athena quá thời gian cho phép.")
        result_set = page["ResultSet"]
        if columns is None:
            columns = [
                item["Name"]
                for item in result_set["ResultSetMetadata"]["ColumnInfo"]
            ]
        for row in result_set["Rows"]:
            values = [item.get("VarCharValue") for item in row["Data"]]
            while len(values) < len(columns):
                values.append(None)
            rows.append(values)

    if not rows:
        return pd.DataFrame(columns=columns)

    if rows[0] == columns:
        rows = rows[1:]

    return pd.DataFrame(rows, columns=columns)


@st.cache_data(ttl=3600, show_spinner="Đang tải dữ liệu từ Amazon Athena...")
def _load_jobs(table, backend):
    df = run_athena_query(
        f"""
        SELECT
            job_id,
            title,
            company,
            location,
            salary_text,
            salary_min,
            salary_max,
            currency,
            salary_unit,
            salary_available,
            experience_months,
            experience,
            level,
            employment_type,
            industry,
            posted_date,
            expired_date,
            first_seen,
            last_seen,
            status,
            source,
            url
        FROM vn_it_job_market.{table}
        WHERE status = 'ACTIVE'
        """
    )

    if df.empty:
        return df

    for column in ("salary_min", "salary_max", "experience_months"):
        if column in df.columns:
            df[column] = pd.to_numeric(df[column], errors="coerce")

    if "salary_available" in df.columns:
        df["salary_available"] = (
            df["salary_available"].astype(str).str.lower().eq("true")
        )

    for column in ("posted_date", "expired_date"):
        if column in df.columns:
            df[column] = pd.to_datetime(df[column], errors="coerce")
    for column in ("first_seen", "last_seen"):
        if column in df.columns:
            df[column] = vietnam_timestamps(df[column])

    return df


@st.cache_data(ttl=3600, show_spinner=False)
def _load_skills(table, backend):
    df = run_athena_query(
        f"""
        SELECT
            job_id,
            skill
        FROM vn_it_job_market.{table}
        """
    )
    if df.empty:
        return pd.DataFrame(columns=["job_id", "skill"])
    return df.dropna(subset=["skill"]).drop_duplicates(subset=["job_id", "skill"])


def load_jobs():
    backend = moderation_settings()["backend"]
    table = "itviec_active_jobs" if backend in ("s3", "dynamodb") else "itviec_current_jobs"
    return _load_jobs(table, backend)


def load_skills():
    backend = moderation_settings()["backend"]
    table = "itviec_active_job_skills" if backend in ("s3", "dynamodb") else "itviec_job_skills"
    return _load_skills(table, backend)


load_jobs.clear = _load_jobs.clear
load_skills.clear = _load_skills.clear




@st.cache_data(ttl=60, show_spinner=False)
def load_job_catalog():
    return run_athena_query("""
        SELECT job_id, title, company, location, status, url
        FROM vn_it_job_market.itviec_current_jobs
    """)


def get_job(job_id):
    # SQL string literal escaping; job existence is checked afresh before moderation.
    if not isinstance(job_id, str) or not job_id.strip() or len(job_id) > 256:
        raise ValueError("Job ID không hợp lệ.")
    escaped = job_id.replace("'", "''")
    result = run_athena_query(f"""
        SELECT job_id, title, company, location, status, url
        FROM vn_it_job_market.itviec_current_jobs
        WHERE job_id = '{escaped}'
    """)
    return result.iloc[0].to_dict() if not result.empty else None
