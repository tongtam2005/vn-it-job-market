# Kiểm chứng đợt cải tiến local 01/11/2026

## Chức năng

- 116 unit tests: PASS. Log tóm tắt ở `tests.txt`.
- UI registration, moderation, Vietnamese, performance safety: PASS.
- UI account improvements: pagination 10 tin/trang, tìm kiếm, fallback snapshot, job bị gỡ, đổi mật khẩu thu hồi phiên, ADMIN khóa USER: PASS.
- Form khôi phục mật khẩu với email giả lập: PASS, token không hiển thị ra UI và mật khẩu được cập nhật qua CAS. Chưa gửi SES thật.
- Node test `test_clock.cjs`: PASS cho 05:59:59→06:00:00, 17:59:59→18:00:00, 00:00:00 theo Asia/Ho_Chi_Minh và dọn timer khi DOM bị gỡ.
- Bộ test moderation cũ được chỉnh để kiểm tra batch API riêng và xác nhận UI chỉ scan bảng state. Trước đây assertion phụ thuộc vào việc import Streamlit thật hay fake; không giảm kiểm tra nhất quán/quyền.

## Kiểm tra trình duyệt

Chạy bản preview loopback chỉ đọc JSON local, chặn SDK AWS. Không giả tạo dữ liệu tuyển dụng và không ghi tài khoản thật.

| Viewport | Chiều rộng trang | Bố cục chart |
|---|---|---|
| 1920×1080 | 1920px | Hàng đầu 562/417/417px; hàng sau khoảng 465px mỗi card |
| 1366×768 | 1366px | 2 card/hàng, khoảng 496px/card |
| 390×844 | 390px | 1 card/hàng, banner xuống dòng |

Card cùng hàng cao khoảng 465.6px. Không có tràn ngang toàn trang trong các trạng thái đã kiểm tra; dataframe vẫn cuộn nội bộ. Đã quan sát đồng hồ chạy 14:53:56→14:53:59 và các thời điểm sau. Đã xác nhận nút mở sidebar trên mobile hoạt động sau sửa CSS. Ảnh desktop/laptop/mobile nằm cùng thư mục; ảnh mobile đầu tiên chụp trước khi sửa nút mở sidebar, không dùng ảnh đó để chứng minh nút hoạt động.

Phân tích lương đã mở trên 190 tin USD/MONTH hợp lệ; UI hiển thị số mẫu, quy tắc không suy đoán và box plot theo level. Chưa kiểm tra mọi trình duyệt hoặc mọi kích thước.

## Hiệu năng

`docs/improvements_benchmark.json`: 7 trang × cold/warm, fake SDK 10ms mỗi call, 5 jobs. Đây không phải đo AWS production hoặc load test nhiều người dùng.

- Dashboard cold: 2 Athena starts; warm: 0.
- Saved/Applications cold: mỗi trang 1 Athena start để lấy tên/công ty; warm: 0. Đây là chi phí mới có chủ đích, một dataset cache chung chứ không N query cho N thẻ.
- Trang cá nhân warm: 1 account read và 1 activity read/lượt render trong fixture.
- Warm timing quan sát: dashboard 0.3633s, saved 0.0746s, applications 0.063s. Chỉ dùng làm tham khảo offline; không cam kết latency thực tế.
- Giới hạn đăng nhập chung thêm CAS khi người dùng gửi form đăng nhập, không thêm ghi S3 khi guest chỉ xem dashboard.

## Dữ liệu và giới hạn

SHA256 clean JSON trước/sau rà soát: `d5970c5c85ea7488587a89c8116cf42a03ca649b39bb6195d03398ed76c3511b`, không đổi.

Không chạy AWS/EC2, không gửi SES thật, không đo tải EC2, không thực hiện khôi phục dữ liệu thật. Cấu hình cảnh báo được sinh cục bộ, chưa qua CloudFormation validate/deploy. CI được chuẩn bị nhưng chưa chạy trên GitHub. Email yêu cầu người gửi SES được xác minh trước khi bật.
