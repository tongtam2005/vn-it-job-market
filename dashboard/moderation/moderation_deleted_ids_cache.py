"""Cache only public tombstone IDs by authoritative revision, never permissions."""
import streamlit as st


class RevisionMoved(RuntimeError):
    pass


@st.cache_data(ttl=300, max_entries=128, show_spinner=False)
def _ids(table, audit_table, bucket, prefix, migration_id, revision, client_identity, _store):
    snapshot = _store.snapshot(ids_only=True)
    if snapshot["revision"] != revision:
        raise RevisionMoved()
    return set(snapshot["deleted_jobs"])


def display_deleted_ids(store, job_ids):
    ids = set(job_ids)
    if not ids:
        return set()
    from moderation.moderation_store_dynamodb import DynamoModerationStore
    if not isinstance(store, DynamoModerationStore):
        return (store.deleted_ids_for(list(ids)) if hasattr(store, "deleted_ids_for") else store.deleted_ids()) & ids
    for _ in range(4):
        meta = store.metadata()  # Always strongly consistent; no cached authorization.
        if meta["deleted_count"] == 0:
            deleted = set()
        else:
            try:
                deleted = _ids(store.table, store.audit_table, store.bucket, store.prefix,
                    meta["migration_id"], meta["revision"], id(store.client), store)
            except RevisionMoved:
                continue
        if store.metadata()["revision"] == meta["revision"]:
            return deleted & ids
    from moderation.moderation_store_local_json import ModerationError
    raise ModerationError("Trạng thái kiểm duyệt đang thay đổi. Vui lòng thử lại.")
