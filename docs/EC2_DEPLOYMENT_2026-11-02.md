# Triển khai EC2 ngày 02/11/2026

Đã bật lại EC2 i-0e6d841407d7baa32 tại ap-southeast-1 và triển khai source local mới.
Địa chỉ sau stop/start: **https://47.128.150.99**. Đây là IP tự cấp, có thể đổi khi stop/start lần sau.

## Release

- SHA256: 0c5f06216552f00400fc8b9b79add6867f695462b55728477c937b5e23d91f71.
- 130 file được kiểm checksum trên EC2, khớp gói phát hành.
- Backup source/config trước cập nhật ở `/var/backups/vnjob-deploy/<SHA256>/` trên máy chủ.
- Giữ môi trường Python cũ; môi trường mới riêng được kiểm pip check trước khi chuyển ứng dụng.
- Runtime mới: Streamlit 1.65.0, pandas 3.0.6, Plotly 7.1.0, PyArrow 25.0.1, boto3 1.43.108.
- Source không chứa Cổng tuyển dụng, phân tích khoảng lương, trang lịch sử/kỹ năng đã gỡ.
  File cũ còn sót trên EC2 được xóa theo danh sách cụ thể sau khi backup.
- Không reset tài khoản, không chạy migration schema hoặc ghi đè dữ liệu tuyển dụng khi triển khai.
  Ba file canonical local được đối chiếu checksum giữ nguyên trước khi bật lại timer.

## Nghiệm thu

- Local: 140 unit tests và 6 bộ UI smoke PASS.
- Với AWS thật trên EC2: dashboard 0 exception/0 error, 8 KPI, 1 bảng việc làm, form đăng ký sẵn sàng.
- Click ô Xem chi tiết mở đúng job; URL ITviec đầy đủ nằm trong chi tiết; thao tác dùng widget payload thật.
- Đọc cấu hình ADMIN trong phiên kiểm thử chỉ đọc: đủ 10 trang, không còn Cổng tuyển dụng.
- Kiểm tra bên ngoài: HTTP 301 về HTTPS mới; HTTPS và health HTTP 200; TLS được xác thực;
  WebSocket với public Origin kết nối thành công.
- EC2 system/instance reachability đều OK.

## Dịch vụ

Dashboard, pipeline timer, projection timer, certificate timer và operations timer hoạt động.
Worker phục hồi được cài với source thuộc root; quyền điều khiển admin đã bật.
Retry lỗi tạm thời giữ giới hạn ít nhất 30 phút và tối đa ba lượt/ngày.

Lịch thu thập tiếp theo: **02:00 ngày 03/11/2026 giờ Việt Nam**, sau đó mỗi ngày 02:00.
Không chủ động chạy crawl thủ công trong đợt cập nhật. Lần thành công gần nhất được ghi nhận
trong run log là lượt cũ; không coi triển khai source là một lượt thu thập dữ liệu mới.

Đã cấp lại chứng chỉ cho IP mới, hạn được CA báo là 09/11/2026. Timer gia hạn tiếp tục hoạt động.
Không mua domain/Elastic IP hoặc tạo thêm EC2. Các cấu hình cảnh báo nâng cao/versioning/PITR
không được kích hoạt trong đợt deploy này.

Chi tiết máy đọc: [ec2_deployment_20261102.json](ec2_deployment_20261102.json).
