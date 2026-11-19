# Tối ưu typography và bố cục local — 01/11/2026

## Phạm vi thay đổi

- `dashboard/assets/theme.css`: typography, spacing, responsive grid, padding card.
- `dashboard/market_dashboard.py`: container mô tả trang và nhãn phần trăm biểu đồ địa điểm.
- Không sửa authentication, moderation, query, cache, schema, pipeline hoặc dữ liệu.

## Hệ thống hiển thị

- Tiêu đề trang: 28–32px, weight 700, line-height 1.2.
- Header: 22–26px; subtitle 11px.
- Mô tả trang: 14px, line-height 1.6; metadata 12px.
- Tiêu đề chart: 16px; subtitle 12px.
- KPI: số 26–30px, padding 20px, chiều cao tối thiểu 120px, gap 16px.
- Header có margin-bottom 24px. KPI và analytics có thêm khoảng cách section.
- Chart padding 20px, khoảng cách hàng 24px, khoảng cách cột 20px.
- Main content max-width 1500px; sidebar vẫn 280px.
- Tài khoản cuối sidebar cách filters thêm 20px.

## Biểu đồ và responsive

- Trên 1500px viewport: hàng đầu xu hướng/kỹ năng/địa điểm theo tỷ lệ 40/30/30.
- Hàng thứ hai doanh nghiệp/kinh nghiệm/cấp bậc chia đều.
- Từ 1001–1500px: hai chart một hàng; từ 1000px trở xuống: một chart một hàng.
- KPI: năm cột desktop, ba cột laptop, hai cột màn hình nhỏ, một cột mobile.
- Plot của sáu chart vẫn 350px, các card trong cùng hàng stretch cùng chiều cao.
- Địa điểm giữ biểu đồ tròn, không chuyển bar. Giữ nguyên Top 5 + Khác; chỉ ghi phần trăm khi lát chiếm ít nhất 5%. Hover vẫn có đầy đủ số lượng/tỷ lệ.
- Biểu đồ lương và bảng việc làm vẫn toàn chiều rộng bên dưới analytics.
- Không đổi giá trị cấp bậc tiếng Anh.

## Kiểm tra

Đạt cả bốn bộ offline: `ui_registration_smoke.py`, `ui_moderation_smoke.py`, `ui_vietnamese_smoke.py`, `ui_performance_safety.py`.
Bao gồm đăng nhập/đăng ký, guest, filters/reset, saved/applications/profile, quyền ADMIN, delete/restore/audit và kiểm tra tối ưu đọc dữ liệu.

Chạy `streamlit run dashboard/app.py` trên loopback cổng riêng 18509: health HTTP 200 `ok`; đã đóng tiến trình kiểm tra. Không thay đổi tiến trình local của người dùng.

Chưa chụp/đo DOM lại ở 1920×1080 và 1366×768 trong lượt này; responsive đã được cấu hình bằng CSS nhưng không khẳng định kiểm chứng trực quan chống tràn/cắt chữ trên trình duyệt. Không chạy benchmark latency AWS. Bảng dữ liệu vẫn được phép cuộn ngang nội bộ để giữ đủ cột.

Không thêm query hoặc dependency. Không đổi backend/data và chưa deploy EC2.
