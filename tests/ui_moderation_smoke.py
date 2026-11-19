"""Real Streamlit dialog smoke test with a temporary control file and no AWS writes."""
from pathlib import Path
import sys
import tempfile
import types
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
import pandas as pd
from streamlit.testing.v1 import AppTest
from moderation_store import ModerationStore, filter_public_jobs
from job_admin_service import JobAdminService

fixture = types.ModuleType("moderation_fixture")
fixture.temp = tempfile.TemporaryDirectory()
fixture.store = ModerationStore(Path(fixture.temp.name) / "job_moderation.json")
fixture.jobs = {
    "itviec_one": dict(job_id="itviec_one", title="Data Engineer", company="ABC", location="Hà Nội", status="ACTIVE", url="https://itviec.com/it-jobs/test"),
    "itviec_two": dict(job_id="itviec_two", title="Python Developer", company="DEF", location="HCM", status="ACTIVE", url="https://itviec.com/it-jobs/test2"),
}
fixture.actor = dict(user_id="admin-1", role="ADMIN", username="admin", email="admin@example.com")
fixture.service = JobAdminService(fixture.store, lambda job_id: fixture.jobs.get(job_id))
sys.modules["moderation_fixture"] = fixture
source = '''
import streamlit as st
import pandas as pd
import auth
import job_management as page
from types import SimpleNamespace
from moderation_fixture import actor, jobs, store, service
auth.current_user = lambda: actor
page.JobAdminService = lambda: service
page.ModerationStore = lambda: store
page.load_job_catalog = lambda: pd.DataFrame(list(jobs.values()))
page.load_job_catalog.clear = lambda: None
page.load_jobs = SimpleNamespace(clear=lambda: None)
page.load_skills = SimpleNamespace(clear=lambda: None)
page.job_management()
'''
try:
    app = AppTest.from_string(source).run()
    assert not app.exception, [error.message for error in app.exception]
    app.button(key="delete_job_start").click().run()
    assert not app.exception, [error.message for error in app.exception]
    assert not fixture.store.path.exists(), "First click must not delete"
    app.button(key="cancel_delete_job").click().run()
    assert not fixture.store.path.exists(), "Cancel must not delete"
    app.button(key="delete_job_start").click().run()
    next(widget for widget in app.selectbox if widget.label == "Lý do xóa").select("Spam")
    next(widget for widget in app.button if widget.label == "Xác nhận xóa").click().run()
    assert not app.exception, [error.message for error in app.exception]
    assert fixture.store.deleted_ids() == {"itviec_one"}
    assert len(fixture.store.read()["audit_log"]) == 1
    visible = filter_public_jobs(pd.DataFrame(list(fixture.jobs.values())), fixture.store)
    assert visible["job_id"].tolist() == ["itviec_two"]
    assert any("Đã xóa mềm" in item.value for item in app.success)
    app.radio(key="admin_jobs_section").set_value("Việc làm đã xóa").run()
    app.button(key="restore_job").click().run()
    assert not app.exception, [error.message for error in app.exception]
    assert fixture.store.deleted_ids() == {"itviec_one"}, "Opening restore must not mutate data"
    app.button(key="cancel_restore_job").click().run()
    assert fixture.store.deleted_ids() == {"itviec_one"}
    app.button(key="restore_job").click().run()
    app.button(key="confirm_restore_job").click().run()
    assert not app.exception, [error.message for error in app.exception]
    assert fixture.store.deleted_ids() == set()
    assert len(fixture.store.read()["audit_log"]) == 2
    assert len(filter_public_jobs(pd.DataFrame(list(fixture.jobs.values())), fixture.store)) == 2
    with patch.object(fixture.service, "get_audit_page", wraps=fixture.service.get_audit_page) as audit_reads:
        app.radio(key="admin_jobs_section").set_value("Quản lý việc làm").run()
        assert not app.exception and audit_reads.call_count == 0
        app.radio(key="admin_jobs_section").set_value("Nhật ký thao tác").run()
        assert not app.exception and audit_reads.call_count == 1
        assert len(app.dataframe[0].value) == 2
    print("ADMIN_AUDIT_LAZY_LOADING_OK")
    before = fixture.store.path.read_bytes()
    fixture.actor = dict(user_id="user-1", role="USER", username="user", email="user@example.com")
    denied = AppTest.from_string(source).run()
    assert not denied.exception
    assert denied.error
    assert not any(button.key == "delete_job_start" for button in denied.button)
    assert fixture.store.path.read_bytes() == before
    print("MODERATION_UI_OK: confirmation, cancellation, delete, audit, public filtering, restore and USER denial")
finally:
    fixture.temp.cleanup()
    sys.modules.pop("moderation_fixture", None)


