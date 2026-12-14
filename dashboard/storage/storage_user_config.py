"""Resolve shared user storage configuration; credentials follow boto3's standard chain."""
from streamlit.errors import StreamlitSecretNotFoundError
from storage.storage_s3_json_store import BUCKET, S3Store


def auth_config():
    import streamlit as st
    try:
        return st.secrets.get("auth", {})
    except (StreamlitSecretNotFoundError, FileNotFoundError):
        return {}


def user_store():
    config = auth_config()
    return S3Store(bucket=config.get("s3_bucket", BUCKET), prefix=config.get("s3_prefix", "users/"))

