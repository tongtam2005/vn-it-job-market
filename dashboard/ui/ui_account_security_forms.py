"""Forms for password change, optional email recovery and USER administration."""
import hashlib
import json
from functools import partial

import pandas as pd
import streamlit as st
from auth.auth_account_security import change_password, update_user_account, mail_enabled, request_code, confirm_code
from storage.storage_s3_json_store import StorageError
from utils.ui import render_section_header


def recovery_form():
    if not mail_enabled():
        return
    with st.expander("Quên mật khẩu?"):
        st.caption("Nhập email để nhận mã có hiệu lực trong 10 phút.")
        with st.form("recovery_request"):
            email = st.text_input("Email nhận mã", max_chars=254)
            send = st.form_submit_button("Gửi mã khôi phục")
        if send:
            try:
                request_code(email, "reset")
                st.success("Nếu email thuộc tài khoản đang hoạt động, mã sẽ được gửi. Vui lòng kiểm tra hộp thư.")
            except (StorageError, ValueError):
                st.error("Chưa xử lý được yêu cầu. Vui lòng thử lại sau.")
        with st.form("recovery_confirm", clear_on_submit=True):
            address = st.text_input("Email tài khoản", max_chars=254)
            code = st.text_input("Mã khôi phục", max_chars=128)
            password = st.text_input("Mật khẩu mới", type="password", max_chars=1024)
            confirmation = st.text_input("Nhập lại mật khẩu mới", type="password", max_chars=1024)
            submit = st.form_submit_button("Đặt lại mật khẩu")
        if submit:
            try:
                confirm_code(address, code, "reset", password, confirmation)
                st.success("Đã đặt lại mật khẩu. Hãy đăng nhập bằng mật khẩu mới.")
            except (StorageError, ValueError) as error:
                st.error(str(error))


def profile_security(user):
    with st.expander("Đổi mật khẩu"):
        with st.form("change_password", clear_on_submit=True):
            current = st.text_input("Mật khẩu hiện tại", type="password", max_chars=1024)
            password = st.text_input("Mật khẩu mới", type="password", max_chars=1024)
            confirmation = st.text_input("Nhập lại mật khẩu mới", type="password", max_chars=1024)
            submit = st.form_submit_button("Đổi mật khẩu")
        if submit:
            try:
                change_password(current, password, confirmation)
                from auth.auth_session_login import logout
                logout()
                st.session_state._auth_notice = "Đã đổi mật khẩu. Vui lòng đăng nhập lại."
                st.rerun()
            except (StorageError, ValueError, PermissionError) as error:
                st.error(str(error))
    if mail_enabled():
        from auth.auth_session_login import configured_users
        verified = configured_users().get(user["username"], {}).get("email_verified", False)
        if verified:
            st.caption("Email đã được xác minh.")
            return
        with st.expander("Xác minh email"):
            if st.button("Gửi mã xác minh", key="verify_send"):
                try:
                    request_code(user["email"], "verify")
                    st.success("Đã nhận yêu cầu gửi mã. Kiểm tra email; mỗi lần gửi cách nhau ít nhất 60 giây.")
                except (StorageError, ValueError) as error:
                    st.error(str(error))
            with st.form("verify_email", clear_on_submit=True):
                token = st.text_input("Mã xác minh", max_chars=128)
                if st.form_submit_button("Xác minh"):
                    try:
                        confirm_code(user["email"], token, "verify")
                        st.rerun()
                    except (StorageError, ValueError) as error:
                        st.error(str(error))


def _select_user_status(table_key, targets):
    state = st.session_state.get(table_key, {})
    cells = state.get("selection", {}).get("cells", [])
    if len(cells) != 1:
        return
    row, column = cells[0]
    if column == "Thao tác" and type(row) is int and 0 <= row < len(targets):
        st.session_state._user_status_target = targets[row]


@st.dialog("Cập nhật tài khoản người dùng", dismissible=False)
def user_status_dialog(target):
    from auth.auth_session_login import require_role, configured_users
    require_role("ADMIN")
    account = configured_users().get(target)
    if not account or account.get("role") != "USER":
        st.warning("Tài khoản không còn khả dụng để thay đổi trạng thái.")
        if st.button("Đóng", key="user_status_close"):
            st.session_state.pop("_user_status_target", None)
            st.rerun()
        return
    st.write("Email:", account.get("email", target))
    current = account.get("enabled", True)
    st.caption("Trạng thái hiện tại: " + ("Hoạt động" if current else "Khóa"))
    with st.form("user_status"):
        enabled = st.radio("Trạng thái mới", [True, False], index=0 if current else 1,
                           horizontal=True, format_func=lambda flag: "Hoạt động" if flag else "Khóa")
        st.caption("Để trống hai ô mật khẩu nếu chỉ đổi trạng thái. Mật khẩu mới cần ít nhất 8 ký tự.")
        password = st.text_input("Mật khẩu mới", type="password", max_chars=1024)
        confirmation = st.text_input("Nhập lại mật khẩu mới", type="password", max_chars=1024)
        confirmed = st.checkbox("Tôi xác nhận cập nhật tài khoản")
        submitted = st.form_submit_button("Cập nhật tài khoản", type="primary")
    if st.button("Hủy", key="user_status_cancel"):
        st.session_state.pop("_user_status_target", None)
        st.rerun()
    if submitted:
        if not confirmed:
            st.warning("Cần xác nhận trước khi cập nhật.")
        elif enabled == current and not password and not confirmation:
            st.info("Chưa có thay đổi trạng thái hoặc mật khẩu.")
        else:
            try:
                update_user_account(target, enabled, password, confirmation)
            except (StorageError, ValueError, PermissionError) as error:
                st.error(str(error))
            else:
                st.session_state.pop("_user_status_target", None)
                st.session_state._user_status_notice = "Đã cập nhật tài khoản. Các phiên cũ của tài khoản đã bị vô hiệu hóa."
                st.rerun()


def manage_user_status():
    from auth.auth_session_login import require_role, configured_users
    require_role("ADMIN")
    with st.container(border=True, key="user_list_card"):
        render_section_header(
            "Danh sách và trạng thái người dùng",
            "Bấm vào cột Thao tác ở từng dòng để khóa/mở khóa hoặc đặt lại mật khẩu tài khoản USER.",
        )
        notice = st.session_state.pop("_user_status_notice", None)
        if notice:
            st.success(notice)
        try:
            accounts = configured_users()
            users = {key: value for key, value in accounts.items() if value.get("role") == "USER"}
            search = st.text_input("Tìm theo địa chỉ email", placeholder="Nhập email người dùng...", key="admin_user_search").strip().casefold()
            users = {key: value for key, value in users.items() if search in value.get("email", "").casefold()}
            if not users:
                st.info("Không có tài khoản USER phù hợp.")
            else:
                keys = sorted(users)
                st.caption(f"Tổng cộng **{len(keys)}** tài khoản USER.")
                frame = pd.DataFrame([
                    {
                        "Email": users[key].get("email", key),
                        "Trạng thái": "Hoạt động" if users[key].get("enabled", True) else "Khóa",
                        "Thao tác": "CONFIGURE →",
                    }
                    for key in keys
                ])
                signature = hashlib.sha256(json.dumps(keys).encode()).hexdigest()[:16]
                table_key = "admin_user_table_" + signature
                st.dataframe(
                    frame.style.set_properties(
                        subset=["Thao tác"],
                        **{"color": "#00F0FF", "font-family": "'JetBrains Mono', monospace", "font-weight": "700"},
                    ),
                    key=table_key,
                    hide_index=True,
                    width="stretch",
                    selection_mode="single-cell",
                    on_select=partial(_select_user_status, table_key, keys),
                )
            target = st.session_state.get("_user_status_target")
            if target:
                user_status_dialog(target)
        except (StorageError, ValueError, PermissionError) as error:
            st.error(str(error))
