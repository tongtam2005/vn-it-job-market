"""Headless projection repair: no job mutation and no new audit events."""
from moderation_store import get_moderation_store
from dynamo_moderation_store import DynamoModerationStore


if __name__ == "__main__":
    store = get_moderation_store()
    if not isinstance(store, DynamoModerationStore):
        raise RuntimeError("Projection worker requires the configured DynamoDB backend")
    revision = store.sync_projection()
    print("MODERATION_PROJECTION_SYNCED", revision)
