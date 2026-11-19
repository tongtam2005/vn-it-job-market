"""Exercise the active Data Quality sections with isolated fixtures and fail on any live SDK."""
from pathlib import Path
import sys
import types
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "dashboard"), str(Path(__file__).parent)]

fixture = types.ModuleType("data_quality_ui_fixture")
fixture.actor = dict(user_id="admin",username="admin",email="admin@example.com",role="ADMIN")
fixture.calls = {"quality":0,"raw":0}
fixture.jobs = pd.DataFrame([dict(job_id=str(i),title="Backend Python Engineer",company="Example",
    location="Hà Nội",level="Senior",experience="3 - 5 năm",status="ACTIVE",skills=["Python","SQL","Docker"],
    salary_min=1000,salary_max=2000,posted_date="2026-10-31" if i<3 else "2026-11-01",url=f"https://itviec.com/it-jobs/{i}") for i in range(7)])
def quality_jobs():
    fixture.calls["quality"] += 1
    return fixture.jobs.copy(deep=True)
def local_document(path):
    fixture.calls["raw"] += 1
    if "current_jobs" in path:
        return {"jobs":fixture.jobs.to_dict("records")}
    return {"checked_at":"fixture", "normalization_drift":[{"job_id":"0","stored":"Junior","predicted":"Senior"}]}
fixture.quality_jobs,fixture.local_document = quality_jobs,local_document
sys.modules[fixture.__name__] = fixture

prefix = '''
import pandas as pd
import auth, quality_page
import data_quality_ui_fixture as fixture
auth.current_user = lambda: fixture.actor
quality_page.local_jobs = fixture.quality_jobs
quality_page.local_document = fixture.local_document
'''
def visit(expression):
    app = AppTest.from_string(prefix + expression,default_timeout=30).run()
    assert not app.exception,[e.message for e in app.exception]
    assert not app.error,[e.value for e in app.error]
    return app
def okay(app):
    assert not app.exception,[e.message for e in app.exception]
    assert not app.error,[e.value for e in app.error]

with patch("boto3.Session",side_effect=AssertionError("Live AWS forbidden")), patch("boto3.client",side_effect=AssertionError("Live AWS forbidden")):
    quality = visit("quality_page.data_quality()")
    assert len(quality.metric) == 3 and fixture.calls["raw"] == 2
    assert not quality.selectbox and not quality.checkbox and not quality.expander and not quality.radio
    headings = [item.value for item in quality.subheader]
    assert all(any(title.startswith(str(i) + ". ") for title in headings) for i in range(1, 10))
    assert any("level hiện tại" in table.value and "Senior" in set(table.value["level hiện tại"]) for table in quality.dataframe)
    fixture.jobs = pd.concat([fixture.jobs.iloc[:1]] * 31, ignore_index=True)
    quality = visit("quality_page.data_quality()")
    assert any(len(table.value) == 31 and "Vấn đề" in table.value for table in quality.dataframe)
    assert not quality.number_input  # No pagination hides records.
    fixture.jobs = pd.DataFrame()
    empty = visit("quality_page.data_quality()")
    assert any("Dataset đang rỗng" in item.value for item in empty.info)
    fixture.jobs = pd.DataFrame([{"level": "Senior"}])
    partial = visit("quality_page.data_quality()")
    assert any("Thiếu trường nguồn" in item.value for item in partial.warning)
    from quality_page import csv_bytes
    exported = csv_bytes(pd.DataFrame({"title": ["=HYPERLINK(1)", " +1", "Senior"]})).decode("utf-8-sig")
    assert "'=HYPERLINK" in exported and "' +1" in exported
    print("QUALITY_ALL_SECTIONS_VISIBLE_EMPTY_SCHEMA_AND_SAFE_EXPORT_OK")
    for actor in (None,dict(user_id="user",role="USER")):
        fixture.actor=actor
        before=fixture.calls["quality"]
        denied=AppTest.from_string(prefix+"quality_page.data_quality()").run()
        assert denied.error and fixture.calls["quality"]==before
    fixture.actor=None
    print("QUALITY_ALL_GROUPS_AND_ADMIN_GUARD_OK")

