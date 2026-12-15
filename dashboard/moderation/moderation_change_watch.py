"""Detect local or S3 control updates in open sessions and invalidate Athena view caches."""
import streamlit as st
import time
from core.core_render_request_cache import begin_render
from moderation.moderation_store_local_json import get_moderation_store, ModerationError


@st.fragment(run_every=60)
def watch_moderation():
    begin_render()
    try:
        store = get_moderation_store()
        if hasattr(store, "metadata"):
            last = st.session_state.get("_moderation_signature")
            checked = st.session_state.get("_projection_checked_at", 0)
            known = isinstance(last, tuple) and last[0] == "dynamodb" and last[-1] != "pending"
            revision = store.metadata()["revision"] if known else None
            if known and last[1] == revision and time.monotonic() - checked < 60:
                signature = last
            else:
                signature = store.signature()
                st.session_state._projection_checked_at = time.monotonic()
        else:
            signature = store.signature()
    except (ModerationError, OSError, ValueError):
        signature = "unreadable"
    previous = st.session_state.get("_moderation_signature")
    if signature == "unreadable":
        return
    if (isinstance(signature, tuple) and signature and signature[0] == "dynamodb"
            and st.session_state.get("_audit_cursor") is not None
            and not isinstance(st.session_state._audit_cursor, dict)):
        # Phase 2 used an integer offset; DynamoDB uses a typed LastEvaluatedKey.
        st.session_state.pop("_audit_cursor", None)
        st.session_state.pop("_audit_cursor_stack", None)
    st.session_state._moderation_signature = signature
    if previous is not None and previous != "unreadable" and previous != signature:
        from datasource.datasource_jobs_athena_query import load_jobs, load_skills
        load_jobs.clear()
        load_skills.clear()
        st.rerun(scope="app")
