"""Offline end-to-end forms: pagination, snapshots, password rotation and USER lock."""
from pathlib import Path
import sys
import types
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "dashboard"), str(Path(__file__).parent)]
import pandas as pd
from streamlit.testing.v1 import AppTest
from s3_store import S3Store
from test_s3_store import FakeS3
from passwords import hash_password

fixture = types.ModuleType("account_improvement_fixture")
fixture.store = S3Store(client=FakeS3())
encoded = hash_password("old-password")
fixture.store.create_account("admin", encoded, "admin@example.com", "ADMIN", bootstrap=True)
fixture.store.create_account("alice", encoded, "alice@example.com")
fixture.actor_id = fixture.store.accounts()["alice"]["user_id"]
fixture.catalog = pd.DataFrame([dict(job_id=f"job-{i}", title=f"Senior Python {i}", company="Example", location="Hà Nội", level="Senior") for i in range(25)])
fixture.calls = 0
fixture.fail_catalog = False
fixture.email_enabled = False
fixture.sent = []
fixture.send = lambda email, token, purpose: fixture.sent.append((email, token, purpose))
def load():
    fixture.calls += 1
    if fixture.fail_catalog:
        raise RuntimeError("offline")
    return fixture.catalog.copy()
fixture.load = load
sys.modules[fixture.__name__] = fixture
for i in range(25):
    fixture.store.save(fixture.actor_id, f"job-{i}", {"title": f"Snapshot {i}", "company": "Example", "level": "Senior"})

prefix = '''
import streamlit as st
import account_improvement_fixture as fixture
import user_storage, account_security, job_data, moderation_store
user_storage.user_store = account_security.user_store = lambda: fixture.store
user_storage.auth_config = account_security.auth_config = lambda: {"backend":"s3", "email_enabled":fixture.email_enabled, "email_sender":"test@example.com"}
account_security._send = fixture.send
job_data.load_jobs = fixture.load
class Control:
    def deleted_ids_for(self, ids): return {"job-24"}
moderation_store.get_moderation_store = lambda: Control()
import personal_listing
personal_listing.load_jobs = fixture.load
import personal_pages
'''
def visit(expression, user="alice"):
    app = AppTest.from_string(prefix + expression, default_timeout=30)
    app.session_state.logged_in = True
    app.session_state._auth_username = user
    app.session_state._auth_version = fixture.store.accounts()[user].get("session_version", 0)
    app.run()
    assert not app.exception, [e.message for e in app.exception]
    return app

with patch("boto3.Session", side_effect=AssertionError("Live AWS forbidden")), patch("boto3.client", side_effect=AssertionError("Live AWS forbidden")):
    saved = visit("personal_pages.saved_jobs()")
    assert fixture.calls == 1
    assert len([b for b in saved.button if str(b.key).startswith("saved_remove_")]) == 10
    assert any("Senior Python" in str(item.value) for item in saved.markdown)
    saved.selectbox(key="saved_page").set_value(3).run()
    assert len([b for b in saved.button if str(b.key).startswith("saved_remove_")]) == 5
    saved.text_input(key="saved_search").set_value("Senior Python 1").run()
    assert saved.session_state.saved_page == 1
    fixture.fail_catalog = True
    fallback = visit("personal_pages.saved_jobs()")
    assert any("Snapshot" in str(item.value) for item in fallback.markdown)
    assert fallback.button(key="saved_open_job-24").disabled
    print("PERSONAL_PAGINATION_SEARCH_SNAPSHOT_AND_REMOVED_JOB_OK")

    original = visit("personal_pages.profile()")
    editor = visit("personal_pages.profile()")
    for label, value in (("Mật khẩu hiện tại", "old-password"), ("Mật khẩu mới", "new-password"), ("Nhập lại mật khẩu mới", "new-password")):
        next(field for field in editor.text_input if field.label == label).set_value(value)
    next(button for button in editor.button if button.label == "Đổi mật khẩu").click().run()
    assert not editor.exception
    assert not editor.session_state.logged_in
    original.run()
    assert not original.session_state.logged_in
    print("PASSWORD_CHANGE_FORM_REVOKES_OTHER_SESSION_OK")

    active = visit("personal_pages.profile()")
    admin = visit("personal_pages.manage_users()", "admin")
    assert not admin.expander
    assert any("Email" in table.value and "alice@example.com" in table.value["Email"].tolist() for table in admin.dataframe)
    import json
    states = admin._tree.get_widget_states()
    selection = states.widgets.add()
    selection.id = admin.dataframe[0].proto.id
    selection.string_value = json.dumps({"selection": {"rows": [], "columns": [], "cells": [[0, "Thao tác"]]}})
    admin._run(widget_state=states)
    assert not admin.exception
    assert any("alice@example.com" in item.value for item in admin.markdown)
    next(widget for widget in admin.radio if widget.label == "Trạng thái mới").set_value(False)
    next(widget for widget in admin.checkbox if widget.label.startswith("Tôi xác nhận")).check()
    old_hash = fixture.store.accounts()["alice"]["password_hash"]
    next(field for field in admin.text_input if field.label == "Mật khẩu mới").set_value("admin-reset-pass")
    next(field for field in admin.text_input if field.label == "Nhập lại mật khẩu mới").set_value("wrong-password")
    next(button for button in admin.button if button.label == "Cập nhật tài khoản").click().run()
    assert not admin.exception and admin.error
    assert fixture.store.accounts()["alice"]["enabled"] is True
    assert fixture.store.accounts()["alice"]["password_hash"] == old_hash
    next(field for field in admin.text_input if field.label == "Nhập lại mật khẩu mới").set_value("admin-reset-pass")
    next(button for button in admin.button if button.label == "Cập nhật tài khoản").click().run()
    assert not admin.exception and fixture.store.accounts()["alice"]["enabled"] is False
    from passwords import verify_password
    assert verify_password("admin-reset-pass", fixture.store.accounts()["alice"]["password_hash"])
    assert not verify_password("new-password", fixture.store.accounts()["alice"]["password_hash"])
    active.run()
    assert not active.session_state.logged_in
    print("ADMIN_LOCK_AND_PASSWORD_RESET_ATOMIC_FORM_OK")
    print("ADMIN_LOCK_FORM_REVOKES_USER_SESSION_OK")

    fixture.store.create_account("bob", encoded, "bob@example.com")
    fixture.email_enabled = True
    recovery = AppTest.from_string(prefix + "\nfrom account_security_ui import recovery_form\nrecovery_form()", default_timeout=30).run()
    next(field for field in recovery.text_input if field.label == "Email nhận mã").set_value("bob@example.com")
    next(button for button in recovery.button if button.label == "Gửi mã khôi phục").click().run()
    token = fixture.sent[-1][1]
    assert token not in " ".join(str(item.value) for item in recovery.markdown)
    for label, value in (("Email tài khoản", "bob@example.com"), ("Mã khôi phục", token),
                         ("Mật khẩu mới", "recovered-pass"), ("Nhập lại mật khẩu mới", "recovered-pass")):
        next(field for field in recovery.text_input if field.label == label).set_value(value)
    next(button for button in recovery.button if button.label == "Đặt lại mật khẩu").click().run()
    assert not recovery.exception and not recovery.error
    assert fixture.store.accounts()["bob"]["session_version"] == 1
    print("OPTIONAL_EMAIL_RECOVERY_FORM_FAKE_DELIVERY_OK")
