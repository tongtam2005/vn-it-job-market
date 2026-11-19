"""Allowlisted operation requests. The web process never runs shell commands."""
import json
import os
from pathlib import Path
import uuid
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
ACTIONS = {"retry_pipeline": "Quét bù / chạy lại hôm nay", "restart_dashboard": "Khởi động lại giao diện"}


def enqueue(actor, action, reason, root=ROOT):
    # Caller must resolve a fresh account first; worker rechecks it before execution.
    if actor.get("role") != "ADMIN" or action not in ACTIONS:
        raise PermissionError("Thao tác quản trị không hợp lệ.")
    if not reason.strip() or len(reason) > 500:
        raise ValueError("Nhập lý do, tối đa 500 ký tự.")
    folder = Path(root) / "data/control/operations"
    folder.mkdir(parents=True, exist_ok=True)
    # Single pending command prevents click storms; worker atomically claims it.
    request = dict(id=uuid.uuid4().hex, action=action, actor=actor["username"],
                   reason=reason.strip(), created_at=datetime.now(timezone.utc).isoformat())
    path = folder / "pending.json"
    try:
        with path.open("x", encoding="utf-8") as stream:
            json.dump(request, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError:
        raise ValueError("Đã có yêu cầu đang chờ xử lý.") from None
    return request["id"]


def panel():
    import streamlit as st
    from auth import require_role
    from user_storage import auth_config
    from render_context import fresh_reads
    with fresh_reads():
        actor = require_role("ADMIN")
    st.subheader("Phục hồi hệ thống")
    folder = ROOT / "data/control/operations"
    results = sorted(folder.glob("result-*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:10]
    if results:
        rows = [json.loads(p.read_text(encoding="utf-8")) for p in results]
        st.dataframe([{"Thao tác": ACTIONS.get(r.get("action"), "Tự động quét bù"),
                       "Kết quả": {"DISPATCHED": "Đã chuyển lệnh", "FAILED": "Thất bại", "UNKNOWN_AFTER_INTERRUPTION": "Cần kiểm tra sau gián đoạn"}.get(r.get("status"), "Chưa xác định"), "Thời điểm": r.get("finished_at"),
                       "Mã yêu cầu": r.get("id")} for r in rows], hide_index=True)
    if not auth_config().get("operations_enabled", False):
        st.info("Chưa bật điều khiển máy chủ. Khi triển khai, cần cài worker vận hành trước khi bật các nút này.")
        return
    st.caption("Yêu cầu được worker kiểm tra quyền và ghi nhật ký. Quét bù dùng lại tiến độ hợp lệ; không xóa dữ liệu cũ.")
    with st.form("operation_request"):
        action = st.selectbox("Thao tác", list(ACTIONS), format_func=ACTIONS.get)
        reason = st.text_input("Lý do", max_chars=500)
        confirm = st.checkbox("Tôi xác nhận thực hiện thao tác đã chọn trên máy chạy ứng dụng.")
        if st.form_submit_button("Gửi yêu cầu phục hồi"):
            if not confirm:
                st.warning("Cần xác nhận trước khi gửi.")
            else:
                try:
                    with fresh_reads():
                        actor = require_role("ADMIN")
                    request_id = enqueue(actor, action, reason)
                    st.success("Đã xếp hàng yêu cầu: " + request_id)
                except (OSError, ValueError, PermissionError) as error:
                    st.error(str(error))
