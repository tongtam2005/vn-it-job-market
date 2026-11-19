"""Offline AppTest request-count benchmark. Timings include simulated SDK latency.

Use the SAME fixture before and after; no live AWS, credentials or user payloads.
"""
import argparse
from collections import Counter
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "dashboard"), str(ROOT / "tests")]
import pandas as pd
import streamlit as st
from streamlit.testing.v1 import AppTest
from s3_store import S3Store, BUCKET
from test_dynamo_moderation import ProjectionS3
from fake_dynamo import FakeDynamo
from dynamo_moderation_store import DynamoModerationStore, STATE_TABLE, AUDIT_TABLE, META_KEY
from dynamo_codec import encode_item
from passwords import hash_password

parser = argparse.ArgumentParser()
parser.add_argument("--output", required=True)
parser.add_argument("--latency-ms", type=float, default=10)
args = parser.parse_args()
calls = Counter()
def tick(name):
    calls[name] += 1
    time.sleep(args.latency_ms / 1000)

class S3(ProjectionS3):
    def get_object(self, **kwargs):
        tick("s3.get.accounts" if kwargs["Key"].endswith("accounts.json") else "s3.get.activity" if "/activity/" in kwargs["Key"] else "s3.get.other")
        return super().get_object(**kwargs)
    def head_object(self, **kwargs):
        tick("s3.head")
        result = super().head_object(**kwargs)
        result.update(ContentLength=len(self.objects[kwargs["Key"]][0]), LastModified=datetime.now(timezone.utc))
        return result
    def put_object(self, **kwargs):
        tick("s3.put")
        return super().put_object(**kwargs)

class DDB(FakeDynamo):
    def get_item(self, **kwargs):
        tick("ddb.get")
        return super().get_item(**kwargs)
    def scan(self, **kwargs):
        tick("ddb.scan")
        return super().scan(**kwargs)
    def query(self, **kwargs):
        tick("ddb.query")
        return super().query(**kwargs)
    def batch_get_item(self, **kwargs):
        tick("ddb.batch")
        return super().batch_get_item(**kwargs)

now = pd.Timestamp.now().normalize()
jobs = pd.DataFrame([dict(job_id=f"job-{n}", title=f"Python Developer {n}", company="Example",
    location="Hà Nội", status="ACTIVE", salary_text="Thỏa thuận", salary_available=True,
    experience="1 - 3 năm", level="Senior", employment_type="Full-time", posted_date=now,
    last_seen=now, url="https://itviec.com/it-jobs/example") for n in range(5)])
skills = pd.DataFrame([dict(job_id=f"job-{n}", skill="Python") for n in range(5)])

class Athena:
    def __init__(self):
        self.frames = {}
    def start_query_execution(self, QueryString, **kwargs):
        tick("athena.start")
        if "COUNT(" in QueryString:
            frame = pd.DataFrame([dict(total_jobs=5, total_companies=1, salary_jobs=5, last_seen=now)])
        elif "CAST(skills AS JSON)" in QueryString:
            frame = jobs.copy()
            frame["skills"] = '["Python"]'
        elif "skill" in QueryString.lower():
            frame = skills
        else:
            frame = jobs if "itviec_current_jobs" in QueryString else jobs[jobs.job_id != "job-4"]
        qid = str(len(self.frames))
        self.frames[qid] = frame
        return {"QueryExecutionId": qid}
    def get_query_execution(self, **kwargs):
        tick("athena.poll")
        return {"QueryExecution": {"Status": {"State": "SUCCEEDED"}}}
    def get_paginator(self, name):
        return self
    def paginate(self, QueryExecutionId):
        tick("athena.results")
        frame = self.frames[QueryExecutionId]
        columns = list(frame.columns)
        rows = [columns] + [[str(value).lower() if isinstance(value, bool) else str(value) for value in row]
                            for row in frame.itertuples(index=False, name=None)]
        return [{"ResultSet": {"ResultSetMetadata": {"ColumnInfo": [{"Name": c} for c in columns]},
                "Rows": [{"Data": [{"VarCharValue": v} for v in row]} for row in rows]}}]

s3, ddb, athena = S3(), DDB(), Athena()
ddb.tables[STATE_TABLE], ddb.tables[AUDIT_TABLE] = {}, {}
ddb.put_item(TableName=STATE_TABLE, Item=encode_item(dict(record_id=META_KEY, project="vn-it-job-market",
    schema_version=1, status="READY", revision=0, deleted_count=0, audit_count=0, migration_id="fixture",
    audit_table=AUDIT_TABLE, projection_bucket=BUCKET, projection_prefix="control/moderation/")))
store = S3Store(client=s3)
store.create_account("admin", hash_password("abcdefgh"), "admin@example.com", "ADMIN", bootstrap=True)
uid = store.accounts()["admin"]["user_id"]
store.save(uid, "job-0")
store.apply(uid, "job-0")
store.save_profile(uid, "Example", "")
for key in ("analytics/itviec/current_jobs.parquet", "clean/itviec/current_jobs_clean.json"):
    s3.put_object(Bucket=BUCKET, Key=key, Body=b"{}", ServerSideEncryption="AES256")
moderation = DynamoModerationStore(ddb, s3)
with tempfile.TemporaryDirectory() as folder:
    from moderation_store import ModerationStore
    moderation._local_gate = ModerationStore(Path(folder) / "gate.json")
    record = dict(job_id="job-4", title="Python Developer 4", company="Example", location="Hà Nội", status="DELETED",
        is_deleted=True, deleted_at="2026-10-28T00:00:00+07:00", deleted_by=uid, previous_status="ACTIVE", reason="Spam", details="")
    event = dict(event_id="fixture-event", action="DELETE_JOB", job_id="job-4", timestamp="2026-10-28T00:00:00+07:00",
        admin_user_id=uid, old_status="ACTIVE", new_status="DELETED", reason="Spam", title=record["title"], company="Example")
    moderation.commit_delete(record, event)
    moderation.sync_projection()

    class Session:
        def __init__(self, **kwargs):
            tick("sdk.session")
        def client(self, service, **kwargs):
            tick("sdk.client")
            return {"s3": s3, "dynamodb": ddb, "athena": athena}[service]

    result = {"fixture": {"latency_ms_per_sdk_call": args.latency_ms, "jobs": 5, "deleted": 1}, "pages": {}}
    with patch("boto3.Session", Session), patch("boto3.client", side_effect=AssertionError("Live client forbidden")):
        pages = {"dashboard": None, "saved": "personal_pages.saved_jobs()", "applications": "personal_pages.application_history()",
            "profile": "personal_pages.profile()", "job_management": "job_management.job_management()",
            "system_status": f"runpy.run_path({str(ROOT / 'dashboard/pages/system_status.py')!r}, run_name='__main__')",
            "quality": "quality_page.data_quality()"}
        for page, expression in pages.items():
            st.cache_data.clear()
            st.cache_resource.clear()
            try:
                from aws_clients import reset_clients
                reset_clients()
            except ImportError:
                pass
            if expression is None:
                app = AppTest.from_file(str(ROOT / "dashboard/app.py"), default_timeout=30)
            else:
                source = """import auth, personal_pages, job_management, admin_monitoring, runpy, quality_page
try:
 from render_context import begin_render
 begin_render()
except ImportError:
 pass
from moderation_watch import watch_moderation
watch_moderation()
auth.render_account_sidebar()
auth.current_user()
""" + expression
                app = AppTest.from_string(source, default_timeout=30)
            app.session_state.logged_in = True
            app.session_state._auth_username = "admin"
            samples = []
            for phase in ("cold", "warm"):
                calls.clear()
                started = time.perf_counter()
                app.run()
                elapsed = time.perf_counter() - started
                assert not app.exception, [e.message for e in app.exception]
                assert not app.error, [e.value for e in app.error]
                samples.append({"phase": phase, "seconds": round(elapsed, 4), "calls": dict(calls)})
            result["pages"][page] = samples
            print(page, json.dumps(samples))
    target = ROOT / args.output
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2), encoding="utf-8")
