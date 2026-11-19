# KPI so với tuần trước — local, cập nhật theo phương án hai hàng

## Hiển thị

- Hàng trên giữ 4 KPI tổng quan hiện tại (jobs, doanh nghiệp, lương công khai, kỹ năng), không gắn tỷ lệ của tin đăng mới vào tổng tin đang hoạt động. Thẻ tin mới chỉ xuất hiện ở hàng tuần để tránh lặp.
- Hàng dưới có 4 KPI: tin đăng mới, doanh nghiệp có tin đăng, tin công khai lương, kỹ năng khác nhau được yêu cầu. Tất cả đều đếm riêng trong từng cohort ngày đăng, áp dụng cùng bộ lọc.
- Hiển thị số kỳ này, số kỳ trước, chênh lệch tuyệt đối và phần trăm: ví dụ `111`, `Kỳ trước: 145 tin`, `-34 tin (-23,4%)`.
- Phần trăm = (kỳ này - kỳ trước) / kỳ trước × 100. Tăng xanh, giảm đỏ, không đổi trung tính. Kỳ trước bằng 0: ghi “Mới phát sinh”; không chia cho 0.
- Mốc dữ liệu dựa trên last_seen lớn nhất, không dùng ngày máy để giả vờ dữ liệu cũ vừa cập nhật.
- Hai khoảng 7 ngày lịch gồm ngày dữ liệu và 6 ngày trước, so với 7 ngày liền trước. Không chồng lấn; loại ngày tương lai và ngày thiếu/sai, thông báo số tin bị loại nếu có. Ngày chốt có thể chưa kết thúc.
- Phạm vi: các tin hiện còn trong dataset đã qua moderation. Không tính lại được tin đã biến mất/hết hạn/bị gỡ khỏi tập hiện tại. Không khẳng định đây là tổng lịch sử toàn thị trường.
- Không đọc snapshot, không thêm truy vấn AWS/Athena cho hàng so sánh. Hai cohort và skills được lọc trên DataFrame đã tải.
- Responsive: 4 thẻ desktop >1500px, 2 thẻ laptop, 1 thẻ ở <=640px. Đã đo không tràn ngang tại 1920, 1366 và 390px; card cùng hàng cao bằng nhau.

## Kiểm thử và kết quả local

7 unit tests weekly: PASS (công thức, 0, ranh giới ngày/giờ Việt Nam, cùng bộ lọc, đúng skills/doanh nghiệp của cohort, không sửa input). UI Vietnamese và performance safety: PASS. Kiểm tra trình duyệt trên JSON local chỉ đọc, SDK bị chặn.

Với dữ liệu local chốt 01/11/2026: kỳ 26/10–01/11 so với 19/10–25/10: tin mới 111/145 (-23,4%), doanh nghiệp 79/87 (-9,2%), tin công khai lương 19/31 (-38,7%), kỹ năng 174/191 (-8,9%). Đây là số của dataset local tại thời điểm kiểm tra, không xác nhận AWS live.

## Cập nhật cleanup ngày 02/11/2026

Đã gỡ bộ tạo/đọc snapshot từng ngày và policy mẫu đi kèm vì không còn trang sử dụng.
Pipeline và exporter chỉ thực hiện các bước đang phục vụ hệ thống. So sánh tuần vẫn dùng hai cohort
ngày đăng trên dataset hiện tại, không thay công thức hoặc thêm truy vấn AWS. Các snapshot đã có
trong data/control/market_history và dữ liệu S3 cũ không bị xóa.

Bộ test hiện hành giữ các kiểm tra cohort, múi giờ, bộ lọc, chênh lệch và chia cho 0;
đã gỡ test riêng của bộ snapshot và API phần trăm cũ không còn caller.
