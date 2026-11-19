"""Render real pages with fake AWS/data; never query or mutate live resources."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dashboard"))
import pandas as pd
import streamlit as st
from streamlit.testing.v1 import AppTest
import auth
import user_storage
import registration
import job_data
import moderation_store
from s3_store import S3Store
from test_s3_store import FakeS3

today = pd.Timestamp.now().normalize()
jobs = pd.DataFrame([dict(job_id="job-1", title="Senior Python Developer", company="Example Company",
    location="Hà Nội", status="ACTIVE", salary_text="Thỏa thuận", salary_available=True,
    experience="1 - 3 năm", level="Senior", employment_type="Full-time", posted_date=today,
    last_seen=today, url="https://itviec.com/it-jobs/example")])
levels = ["Senior", "Intern", "Fresher", "Junior", "Middle", "Lead", "Principal", "Architect",
          "Expert", "Manager", "Head", "Director", "Executive", "All levels", "Không xác định"]
jobs = pd.DataFrame([dict(jobs.iloc[0], job_id=f"job-{index + 1}", level=level, title=f"{level} Python Developer")
                     for index, level in enumerate(levels)])
skills = pd.DataFrame([dict(job_id="job-1", skill="Python")])
store = S3Store(client=FakeS3())
store.create_account("admin", "not-used-for-login", "admin@example.com", "ADMIN", bootstrap=True)
user_storage.auth_config = lambda: {"backend": "s3", "allow_registration": True}
user_storage.user_store = lambda: store
registration.auth_config = user_storage.auth_config
registration.user_store = user_storage.user_store
actor = None
def current_actor():
    auth.init_session()
    return actor
auth.current_user = current_actor
for name, value in (("load_jobs", jobs), ("load_job_catalog", jobs), ("load_skills", skills)):
    def load(value=value):
        return value.copy(deep=True)
    load.clear = lambda: None
    setattr(job_data, name, load)


class FakeAthena:
    calls = 0
    def start_query_execution(self, **kwargs):
        self.calls += 1
        return {"QueryExecutionId": "fake"}
    def get_query_execution(self, **kwargs):
        return {"QueryExecution": {"Status": {"State": "SUCCEEDED"}}}
    def get_paginator(self, name):
        return self
    def paginate(self, **kwargs):
        columns = ["total_jobs", "total_companies", "salary_jobs", "last_seen"]
        values = ["1", "1", "1", "2026-10-28 00:00:00"]
        return [{"ResultSet": {"ResultSetMetadata": {"ColumnInfo": [{"Name": c} for c in columns]},
            "Rows": [{"Data": [{"VarCharValue": v} for v in row]} for row in (columns, values)]}}]


athena = FakeAthena()
s3 = SimpleNamespace(head_object=lambda **kwargs: {"ContentLength": 1024, "LastModified": datetime.now(timezone.utc)})
session = SimpleNamespace(client=lambda name, **kwargs: athena if name == "athena" else s3)


def click_job_detail(app, row):
    # AppTest has no dataframe selection helper; send the native widget payload.
    states = app._tree.get_widget_states()
    selection = states.widgets.add()
    selection.id = app.dataframe[0].proto.id
    selection.string_value = json.dumps({"selection": {"rows": [], "columns": [], "cells": [[row, "_details"]]}})
    app._run(states)
    return app

with tempfile.TemporaryDirectory() as folder, \
     patch("boto3.Session", return_value=session), \
     patch("boto3.client", side_effect=AssertionError("Unexpected AWS client")):
    control = moderation_store.ModerationStore(Path(folder) / "control.json")
    moderation_store.get_moderation_store = lambda: control
    with patch.object(store.client, "get_object", wraps=store.client.get_object) as guest_reads:
        app = AppTest.from_file(str(ROOT / "dashboard/app.py"), default_timeout=30).run()
        assert not any(call.kwargs.get("Key", "").endswith("accounts.json") for call in guest_reads.call_args_list), "Guest browsing must not read the account directory"
    assert not app.exception, [e.message for e in app.exception]
    assert not app.error, [e.value for e in app.error]
    assert len(app.metric) == 8 and len(app.dataframe) == 1
    assert not any(item.label == "Việc làm mới · 7 ngày" for item in app.metric), "New jobs appear only in the weekly row"
    assert all(not item.delta for item in list(app.metric)[:4]), "Current totals are separate from weekly cohorts"
    assert all(item.delta for item in list(app.metric)[4:]), "Each weekly KPI must show a change"
    assert any("7 ngày liền trước:" in item.value for item in app.caption)
    assert any(b.key == "auth_open_login" for b in app.button)
    assert not any(b.key == "auth_show_signup" for b in app.button)
    assert not any(field.label == "Email đăng nhập" for field in app.text_input)
    app.button(key="auth_open_login").click().run()
    assert any(b.key == "auth_show_signup" for b in app.button)
    app.button(key="auth_close_login").click().run()
    assert not any(field.label == "Email đăng nhập" for field in app.text_input)
    assert not any(b.label == "Tạo tài khoản" for b in app.button)
    assert app.dataframe[0].value.iloc[0]["title"] == "Senior Python Developer"
    assert app.dataframe[0].value.iloc[0]["level"] == "Senior"
    assert jobs.iloc[0]["level"] == "Senior", "Source data must remain unchanged"
    assert set(app.dataframe[0].value["level"]) == set(levels)
    assert "url" not in app.dataframe[0].value
    assert set(app.dataframe[0].value["_details"]) == {"Xem chi tiết →"}
    assert not any(button.key == "open_job" for button in app.button)
    level_filter = next(widget for widget in app.sidebar.multiselect if "Cấp bậc" in widget.label)
    assert level_filter.options == sorted(levels)
    level_chart_checked = False
    for chart in app.get("plotly_chart"):
        spec = json.loads(chart.proto.spec)
        if spec.get("layout", {}).get("yaxis", {}).get("title", {}).get("text") == "Cấp bậc":
            assert {value for trace in spec["data"] for value in trace["y"]} == set(levels)
            level_chart_checked = True
        for axis in ("xaxis", "yaxis"):
            text = spec.get("layout", {}).get(axis, {}).get("title", {}).get("text", "")
            assert text not in ("jobs", "company", "skill", "level", "experience"), text
    assert level_chart_checked
    level_filter.set_value(["Senior"]).run()
    assert not app.exception and set(app.dataframe[0].value["level"]) == {"Senior"}
    assert jobs["level"].tolist() == levels
    assert all(not metric.delta for metric in list(app.metric)[:4]), "Stock KPIs must not use posting-cohort percentages"
    app.text_input(key="market_filter_keyword").set_value("NO_MATCH_UI_FIXTURE").run()
    assert any("Không có dữ liệu phù hợp" in info.value for info in app.info)
    app.button(key="reset_empty_filters").click().run()
    assert not app.exception and len(app.dataframe[0].value) == len(jobs)
    assert app.session_state.market_filter_keyword == "" and app.session_state.market_filter_level == []
    print("COMPACT_GUEST_LOGIN_KPI_AND_RESET_FILTERS_OK")
    print("ENGLISH_LEVEL_FILTER_CHART_TABLE_AND_BACKEND_VALUES_OK")
    print("VIETNAMESE_PUBLIC_DASHBOARD_OK: guest, four totals and four weekly comparisons, no repeated new-jobs tile")

    guest_action = AppTest.from_file(str(ROOT / "dashboard/app.py"), default_timeout=30).run()
    guest_action.button(key="auth_open_login").click().run()
    guest_action.button(key="auth_close_login").click().run()
    click_job_detail(guest_action, 1)
    assert not guest_action.exception, [e.message for e in guest_action.exception]
    assert guest_action.session_state.selected_job_id == "job-2"
    assert any("Cấp bậc: Intern" in text.value for text in guest_action.markdown)
    assert any(link.proto.url == jobs.iloc[1]["url"] and link.proto.label == jobs.iloc[1]["url"]
               for link in guest_action.get("link_button"))
    print("TABLE_DETAIL_OPENS_MATCHING_JOB_AND_SOURCE_LINK_IS_IN_DETAILS_OK")
    guest_action.button(key="job_save").click().run()
    assert not guest_action.exception and guest_action.session_state.pending_action == "save"
    assert any(field.label == "Email đăng nhập" for field in guest_action.text_input)
    print("CLOSED_LOGIN_REOPENS_FOR_NEW_PENDING_ACTION_OK")

    actor = dict(user_id="user", username="user", email="user@example.com", role="USER")
    for action in ("save", "apply"):
        pending = AppTest.from_file(str(ROOT / "dashboard/app.py"), default_timeout=30)
        pending.session_state.selected_job_id = "job-1"
        pending.session_state.pending_action = action
        pending.run()
        assert not pending.exception
        assert any("Cấp bậc: Senior" in text.value for text in pending.markdown)
        pending.button(key="confirm_job_action").click().run()
        assert not pending.exception, [e.message for e in pending.exception]
        assert not pending.error, [e.value for e in pending.error]
        assert pending.session_state.pending_action is None
        assert pending.session_state.selected_job_id == "job-1"
    assert store.is_saved("user", "job-1")
    assert store.application("user", "job-1")["status"] == "APPLIED"
    print("PENDING_ACTION_CONFIRMATION_SAVE_AND_APPLY_OK")

    saved_page = AppTest.from_string("import personal_pages\npersonal_pages.saved_jobs()").run()
    assert not saved_page.exception
    saved_page.button(key="saved_remove_job-1").click().run()
    assert not saved_page.exception and not store.is_saved("user", "job-1")
    history_page = AppTest.from_string("import personal_pages\npersonal_pages.application_history()").run()
    next(widget for widget in history_page.selectbox if widget.label == "Trạng thái").set_value("INTERVIEW")
    next(b for b in history_page.button if b.label == "Cập nhật trạng thái").click().run()
    assert not history_page.exception and store.application("user", "job-1")["status"] == "INTERVIEW"
    profile_page = AppTest.from_string("import personal_pages\npersonal_pages.profile()").run()
    profile_page.text_input[0].set_value("Người thử nghiệm")
    profile_page.text_area[0].set_value("Hồ sơ kiểm thử local")
    next(b for b in profile_page.button if b.label == "Lưu hồ sơ").click().run()
    assert not profile_page.exception and store.state("user")["profile"]["display_name"] == "Người thử nghiệm"
    print("USER_SAVED_APPLICATIONS_PROFILE_FORMS_OK")

    actor = dict(user_id="admin", username="admin", email="admin@example.com", role="ADMIN")
    users_page = AppTest.from_string("import personal_pages\npersonal_pages.manage_users()").run()
    for label, value in (("Email", "new-user@example.com"), ("Mật khẩu ban đầu", "test-password"),
                         ("Nhập lại mật khẩu", "test-password")):
        next(field for field in users_page.text_input if field.label == label).set_value(value)
    next(b for b in users_page.button if b.label == "Tạo người dùng").click().run()
    assert not users_page.exception and store.accounts()["new-user@example.com"]["role"] == "USER"
    print("ADMIN_CREATE_USER_FORM_OK")
    with patch("streamlit.Page", wraps=st.Page) as page_factory:
        navigation = AppTest.from_file(str(ROOT / "dashboard/app.py"), default_timeout=30).run()
    assert not navigation.exception and not navigation.error
    assert [call.kwargs["title"] for call in page_factory.call_args_list] == [
        "Tổng quan thị trường", "Việc làm đã lưu", "Lịch sử ứng tuyển", "Hồ sơ cá nhân",
        "Trạng thái hệ thống", "Quản lý người dùng", "Quản lý việc làm",
        "Chất lượng dữ liệu"]
    assert not any(call.kwargs.get("url_path") in ("historical-analytics", "skill-intelligence", "recruitment", "deleted-jobs", "crawl-status") for call in page_factory.call_args_list)
    status_page = page_factory.call_args_list[4]
    assert status_page.args[0] == "pages/system_status.py"
    assert status_page.kwargs["url_path"] == "System_Status"
    navigation.switch_page("pages/system_status.py").run()
    assert not navigation.exception and not navigation.error
    assert "Trạng thái hệ thống" in navigation.title[0].value
    print("RENAMED_PAGE_NAVIGATION_ORDER_AND_URL_OK")
    system = AppTest.from_file(str(ROOT / "dashboard/pages/system_status.py"), default_timeout=20).run()
    assert not system.exception, [e.message for e in system.exception]
    assert not system.error, [e.value for e in system.error]
    assert "Trạng thái hệ thống" in system.title[0].value
    for table in system.dataframe:
        assert not set(table.value["Trạng thái"]) & {"ONLINE", "READY", "CONFIGURED", "RUNNING", "ERROR"}
    print("VIETNAMESE_SYSTEM_STATUS_OK")

    import admin_monitoring
    import quality_page
    quality_page.local_jobs = lambda: jobs.copy()
    quality_page.local_document = lambda path: {}
    quality = AppTest.from_string("import admin_monitoring\nadmin_monitoring.data_quality()").run()
    assert not quality.exception
    assert "1. Thiếu dữ liệu" in [item.value for item in quality.subheader]
    print("VIETNAMESE_QUALITY_OK")

    calls = athena.calls
    actor = dict(user_id="user", username="user", email="user@example.com", role="USER")
    denied = AppTest.from_file(str(ROOT / "dashboard/pages/system_status.py")).run()
    assert denied.error and not denied.exception
    assert athena.calls == calls, "Denied role must not query data"
    print("ADMIN_ROLE_GUARD_PRESERVED")
