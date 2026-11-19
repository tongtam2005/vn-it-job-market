"""ADMIN-only diagnostics and review; no data-writing controls."""
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit
import pandas as pd
import streamlit as st

from auth import require_role
from analytics_sources import local_jobs, local_document
from ui_labels import display_frame
from quality_analysis import inspect_quality, detail_rows, level_review, affected_count
from render_context import profiled
from time_utils import latest_observation


def csv_bytes(frame):
    # Prevent spreadsheet formula execution when exporting untrusted source text.
    def safe(value):
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value
    return frame.map(safe).to_csv(index=False).encode("utf-8-sig")


def table_page(frame, key):
    if frame.empty:
        st.info("Không có tin được ghi nhận trong nhóm này.")
        return
    shown = display_frame(frame).copy()
    # Render source links directly in the table instead of a hidden detail form.
    if "Liên kết" in shown:
        def source_url(value):
            try:
                parsed = urlsplit(value) if isinstance(value, str) else None
                return value if parsed and parsed.scheme == "https" and parsed.netloc == "itviec.com" and parsed.path.startswith("/it-jobs/") else None
            except ValueError:
                return None
        shown["Liên kết"] = shown["Liên kết"].map(source_url)
    st.caption(f"{len(frame):,} tin · Toàn bộ danh sách bên dưới; cuộn bảng để xem thêm.")
    st.dataframe(shown, hide_index=True, width="stretch", height=min(520, 40 + 35 * len(frame)),
        column_config={"Liên kết": st.column_config.LinkColumn("Tin gốc ITviec", display_text="Mở tin gốc")})
    st.download_button("Tải danh sách CSV", csv_bytes(shown), file_name=key + ".csv", mime="text/csv", key=key + "_download")


@profiled("page.data_quality")
def data_quality():
    require_role("ADMIN")  # Guard before local files or cached datasets.
    st.title("Chất lượng dữ liệu")
    st.caption("Phát hiện vấn đề, ưu tiên kiểm tra và xuất danh sách đối chiếu. Kiểm tra toàn bộ trạng thái nguồn, kể cả tin không hiển thị công khai.")
    st.caption("Dữ liệu sạch trên máy chạy ứng dụng")
    if st.button("Đọc lại dữ liệu kiểm tra", key="quality_reload"):
        from analytics_sources import read_json
        read_json.clear()
    try:
        jobs = local_jobs().reset_index(drop=True)
    except Exception:
        st.error("Chưa đọc được dữ liệu sạch trên máy chạy ứng dụng. Kiểm tra tệp dữ liệu hoặc trạng thái xử lý.")
        return
    st.caption("Nguồn: data/clean/itviec/current_jobs_clean.json")
    observed = latest_observation(jobs)
    if not pd.isna(observed):
        st.caption("Lần ghi nhận tin gần nhất: " + observed.strftime("%d/%m/%Y %H:%M") + " (giờ Việt Nam)")
        if pd.Timestamp.now(tz="Asia/Ho_Chi_Minh") - observed > pd.Timedelta(hours=30):
            st.warning("Dữ liệu sạch trên máy này đã hơn 30 giờ chưa ghi nhận tin mới. Bản local không tự đồng bộ từ EC2; hãy kiểm tra nguồn trước khi dùng báo cáo.")
    if jobs.empty:
        st.info("Dataset đang rỗng. Chưa có cơ sở đánh giá chất lượng; kiểm tra nguồn hoặc trạng thái thu thập.")
        return
    result = inspect_quality(jobs)
    st.caption("Thời điểm đánh giá: " + datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%d/%m/%Y %H:%M:%S") + " (giờ Việt Nam). Đây là giờ kiểm tra, không phải giờ nguồn được cập nhật.")
    with st.container(key="quality_kpis"):
        columns = st.columns(3)
        columns[0].metric("Tổng số việc làm", f"{result['total']:,}")
        columns[1].metric("Tin cần ưu tiên kiểm tra", "—" if affected_count(result, {"Ưu tiên cao"}) is None else affected_count(result, {"Ưu tiên cao"}))
        columns[2].metric("Tin cần đối chiếu", "—" if affected_count(result) is None else affected_count(result))
    st.caption("Mỗi tin chỉ được đếm một lần trong hai ô số tin cần kiểm tra; một tin có thể có nhiều vấn đề. Các bảng chi tiết liệt kê tất cả tin liên quan.")
    high = affected_count(result, {"Ưu tiên cao"})
    if high:
        st.warning(f"Có {high:,} tin thuộc nhóm ưu tiên cao. Xem danh sách chi tiết bên dưới để đối chiếu; chưa kết luận mọi tin đều sai.")
    elif high is None:
        st.warning("Thiếu trường nguồn để chạy các kiểm tra ưu tiên cao. Chưa thể kết luận dataset đạt.")
    else:
        st.success("Chưa phát hiện vấn đề ưu tiên cao theo các trường và quy tắc hiện có.")
    sections = ["Thiếu dữ liệu", "Trùng dữ liệu", "Level chưa xác định", "Salary bất thường", "Location bất thường", "Trạng thái bất thường", "Lương chưa công khai dạng số", "Kinh nghiệm chưa xác định", "Đối chiếu cấp bậc"]
    names = {"Level chưa xác định": "Cấp bậc chưa xác định", "Salary bất thường": "Lương bất thường", "Location bất thường": "Địa điểm bất thường"}
    st.caption("Các nhóm được liệt kê đầy đủ bên dưới. Một tin có thể xuất hiện trong nhiều nhóm. Bấm Mở tin gốc trong bảng để đối chiếu.")
    for index, section in enumerate(sections[:-1]):
        st.subheader(f"{index + 1}. {names.get(section, section)}")
        table_page(detail_rows(jobs, result, section), "quality_detail_" + str(index))
    st.subheader("9. Đối chiếu cấp bậc")
    raw, report = [], None
    try:
        raw = local_document("data/current/itviec/current_jobs.json").get("jobs", [])
    except (OSError, ValueError):
        pass
    try:
        report = local_document("docs/quality_review/summary.json")
    except (OSError, ValueError):
        pass
    st.caption("Chỉ đề xuất để đối chiếu, không ghi dữ liệu. level_raw trống nếu nguồn không có. Trạng thái review chưa được xác nhận bởi người đánh giá.")
    if report:
        st.caption(f"Báo cáo trước có {len(report.get('normalization_drift', []))} ứng viên; thời điểm {report.get('checked_at', 'không rõ')}. Đối chiếu dưới đây dùng level hiện tại, không khẳng định báo cáo cũ còn là lỗi.")
    reviewed = level_review(jobs, raw, report)
    table_page(reviewed, "quality_review")
