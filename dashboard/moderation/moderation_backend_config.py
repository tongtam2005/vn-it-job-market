"""DynamoDB is the production default; legacy stores remain explicit migration options."""
from storage.storage_s3_json_store import BUCKET


def moderation_settings():
    defaults = {"backend": "dynamodb", "s3_bucket": BUCKET, "s3_prefix": "control/moderation/",
                "dynamodb_table": "vn-it-job-market-moderation",
                "audit_table": "vn-it-job-market-moderation-audit", "region": "ap-southeast-1"}
    try:
        import streamlit as st
        from streamlit.errors import StreamlitSecretNotFoundError
    except ImportError:
        return defaults
    try:
        configured = st.secrets.get("moderation", {})
    except (StreamlitSecretNotFoundError, FileNotFoundError):
        return defaults
    result = dict(defaults, **dict(configured))
    if result["backend"] not in ("local", "s3", "dynamodb"):
        raise ValueError("moderation.backend phải là local, s3 hoặc dynamodb.")
    return result
