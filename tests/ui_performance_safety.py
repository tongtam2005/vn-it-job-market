"""Native Streamlit cache tests using fake clients only; no real account writes."""
from pathlib import Path
import sys
from unittest.mock import patch
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "dashboard"), str(Path(__file__).parent)]
from test_dynamo_moderation import DynamoModerationTests
from moderation_reads import display_deleted_ids, _ids
from moderation_store import ModerationError
import job_data

fixture = DynamoModerationTests()
fixture.setUp()
try:
    _ids.clear()
    store = fixture.first
    store.commit_delete(fixture.record(), fixture.event())
    assert display_deleted_ids(store, ["itviec_one", "other"]) == {"itviec_one"}
    before = fixture.ddb.scans
    assert display_deleted_ids(store, ["itviec_one", "other"]) == {"itviec_one"}
    assert fixture.ddb.scans == before, "Stable revision must reuse public tombstone IDs"
    with patch.object(fixture.ddb, "get_item", wraps=fixture.ddb.get_item) as reads:
        assert display_deleted_ids(store, ["itviec_one"] + [f"other-{n}" for n in range(1100)]) == {"itviec_one"}
        assert reads.call_count == 2, "Warm list uses two strong revision checks, never per-job reads"
    store.commit_restore("itviec_one", {"job_id": "itviec_one", "status": "ACTIVE"}, fixture.event(action="RESTORE_JOB"))
    assert display_deleted_ids(store, ["itviec_one"]) == set(), "Restore must be visible immediately"
    store.commit_delete(fixture.record(), fixture.event())
    assert display_deleted_ids(store, ["itviec_one"]) == {"itviec_one"}, "Delete must be visible immediately"
    fixture.ddb.fail = True
    try:
        display_deleted_ids(store, ["itviec_one"])
        raise AssertionError("A cached ID set must never bypass live metadata permission checks")
    except ModerationError:
        pass
    fixture.ddb.fail = False
    print("REVISION_CACHE_INVALIDATION_AND_FAIL_CLOSED_OK")
finally:
    fixture.tearDown()

class Query:
    def __init__(self, status): self.status, self.stopped = status, 0
    def start_query_execution(self, **kwargs): return {"QueryExecutionId": "fixture"}
    def get_query_execution(self, **kwargs):
        return {"QueryExecution": {"Status": {"State": self.status, "StateChangeReason": "fixture failure"}}}
    def stop_query_execution(self, **kwargs): self.stopped += 1

running = Query("RUNNING")
with patch.object(job_data, "get_athena_client", return_value=running):
    try:
        job_data.run_athena_query("SELECT fixture", timeout=0)
        raise AssertionError("Missing timeout")
    except TimeoutError:
        assert running.stopped == 1
failed = Query("FAILED")
with patch.object(job_data, "get_athena_client", return_value=failed):
    try:
        job_data.run_athena_query("SELECT fixture")
        raise AssertionError("Failed query must not be cached or retried forever")
    except RuntimeError:
        pass
print("ATHENA_TIMEOUT_AND_TERMINAL_FAILURE_OK")

import importlib.util
with patch("boto3.Session", side_effect=AssertionError("Import must not create AWS sessions")), \
     patch("boto3.client", side_effect=AssertionError("Import must not create AWS clients")):
    root = Path(__file__).resolve().parents[1]
    for index, relative in enumerate(("dashboard/market_dashboard.py", "dashboard/pages/system_status.py")):
        spec = importlib.util.spec_from_file_location(f"page_import_check_{index}", root / relative)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
print("PAGE_IMPORTS_DO_NOT_QUERY_AWS_OK")
