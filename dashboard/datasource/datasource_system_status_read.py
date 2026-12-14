"""Short-lived successful status reads; no network at module import."""
import streamlit as st
from core.core_aws_client_cache import get_client
from datasource.datasource_jobs_athena_query import run_athena_query
from storage.storage_s3_json_store import BUCKET

SUMMARY_SQL = "\n            SELECT\n                COUNT(*) AS total_jobs,\n\n                COUNT(\n                    DISTINCT company\n                ) AS total_companies,\n\n                SUM(\n                    CASE\n                        WHEN salary_available = true\n                        THEN 1\n                        ELSE 0\n                    END\n                ) AS salary_jobs,\n\n                MAX(last_seen)\n                AS last_seen\n\n            FROM\n                vn_it_job_market.itviec_current_jobs\n\n            WHERE\n                status = 'ACTIVE'\n            "

@st.cache_data(ttl=45, max_entries=1, show_spinner=False)
def load_summary():
    return run_athena_query(SUMMARY_SQL)

@st.cache_data(ttl=45, max_entries=8, show_spinner=False)
def object_info(key):
    try:
        result = get_client("s3").head_object(Bucket=BUCKET, Key=key)
        return {"exists": True, "size": result["ContentLength"], "modified": result["LastModified"]}
    except Exception as error:
        code = getattr(error, "response", {}).get("Error", {}).get("Code")
        if code in ("404", "NoSuchKey", "NotFound"):
            return {"exists": False, "size": 0, "modified": None}
        raise

def clear_status():
    load_summary.clear()
    object_info.clear()
