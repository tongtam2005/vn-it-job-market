"""Headless projection repair: no job mutation and no new audit events."""
import sys
from pathlib import Path

# Run as a script by systemd: make the dashboard packages importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from moderation.moderation_store_local_json import get_moderation_store
from moderation.moderation_store_dynamodb import DynamoModerationStore


if __name__ == "__main__":
    store = get_moderation_store()
    if not isinstance(store, DynamoModerationStore):
        raise RuntimeError("Projection worker requires the configured DynamoDB backend")
    revision = store.sync_projection()
    print("MODERATION_PROJECTION_SYNCED", revision)
