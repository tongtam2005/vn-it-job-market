# Thu gọn nội dung lặp — local 01/11/2026

> Cập nhật 02/11/2026: hai trang Lịch sử/Kỹ năng và phần phân tích khoảng lương đã được gỡ cả source theo yêu cầu. Bảng dưới ghi lại đợt thu gọn trước đó; xem UNUSED_CODE_CLEANUP.md cho trạng thái hiện hành.

| Nội dung bị lặp | Điều chỉnh |
|---|---|
| Việc làm mới 7 ngày xuất hiện ở cả hai hàng KPI | Bỏ thẻ ở hàng tổng; chỉ giữ “Tin đăng mới” kèm so sánh tuần. Tổng quan còn 4 thẻ tổng + 4 thẻ tuần |
| Tổng số tin theo ngày có ở Tổng quan và Lịch sử | Bỏ bản lặp theo ngày tại Lịch sử; giữ tổng theo tuần/tháng và các breakdown theo thời gian |
| Ba biểu đồ company/location/level lặp kiểu trình bày trên trang Kỹ năng | Bỏ ba chart; dữ liệu riêng của nhóm nghề chuyển thành một bảng chọn xem trong expander, không lẫn với phân bố toàn thị trường |
| Bảng top skills lặp ngay dưới chart | Mặc định chỉ chart, mở bảng khi chọn “Xem số liệu kỹ năng” |
| Bảng cặp skills lặp heatmap | Chỉ mở khi chọn “Xem danh sách cặp kỹ năng” |
| Bảng lương lặp số đã có trên chart/hover | Chỉ mở khi chọn “Xem số liệu lương chi tiết” |
| Duplicate ID và unknown level lặp giữa KPI và bảng quality | Giữ trên KPI, bỏ hai dòng lặp trong bảng kiểm tra; bảng chi tiết/rule score vẫn còn |
| Giải thích nguồn local lặp dài trên các trang | Chuyển vào help của ô chọn nguồn |

Giữ các phân tích khác phạm vi: top skills toàn thị trường và top skills theo nghề; snapshot active và snapshot kỹ năng; phân bố hiện tại và thay đổi theo kỳ. Không coi các chỉ số khác tập mẫu là số liệu trùng nhau.

Không đổi dữ liệu, công thức, mapping nghề/level, authentication, storage, moderation hoặc pipeline. Không deploy EC2. CSS KPI tổng đổi 4 cột desktop, 2 laptop/tablet, 1 mobile.
