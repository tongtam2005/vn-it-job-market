# Việt hóa giao diện và hợp nhất luồng xác thực

Ngày hoàn thành bản local: 28/10/2026.

**Chỉ chỉnh sửa tại E:/vn-it-job-market. Chưa đẩy lên EC2, không bật EC2,
không thay đổi tài nguyên AWS.**

## Luồng đăng nhập và đăng ký

- Khách mặc định thấy dòng trạng thái và nút Đăng nhập gọn dưới header; chưa render form.
- Bấm Đăng nhập để mở card xác thực; Đóng biểu mẫu để trở về dashboard compact.
- Bên dưới có “Bạn chưa có tài khoản?” và nút Đăng ký nếu backend cho phép.
- Đăng ký chuyển sang form ngay trong cùng card, ẩn form đăng nhập.
- Form gồm email, mật khẩu, xác nhận mật khẩu, tên hiển thị tùy chọn và nút Tạo tài khoản.
- Nút Quay lại đăng nhập chuyển về form đăng nhập và giữ khu vực mở.
- Tạo tài khoản gọi nguyên register_user; role luôn USER. Không có trường chọn role.
- Giữ cơ chế tự đăng nhập hiện tại. Nếu đăng nhập ngay chưa được, quay về form
  đăng nhập và điền email mới tạo. Không tạo lại tài khoản khi chỉ đăng nhập lỗi.
- Tên hiển thị dùng API cập nhật hồ sơ có sẵn sau khi đăng nhập. Nếu chỉ bước lưu
  tên lỗi, tài khoản vẫn được giữ và giao diện hướng dẫn cập nhật trong hồ sơ.
- Chuyển form và đăng nhập/đăng ký không xóa selected_job_id hoặc pending_action.
- Đăng xuất vẫn xóa trạng thái cá nhân; thêm dọn trạng thái dialog khôi phục.
- Không thêm nút quên mật khẩu, xác minh email hoặc đăng nhập mạng xã hội giả.

## Phạm vi Việt hóa

Menu, tiêu đề trang, thanh bên, banner tổng quan, chỉ số, chú thích biểu đồ,
nhãn trục và thông tin khi rê chuột; form xác thực; trang cá nhân; bảng quản trị,
trạng thái việc làm, ứng tuyển, vai trò, lý do xóa và nhật ký thao tác; trang trạng
thái hệ thống, chất lượng dữ liệu và thu thập dữ liệu.

Khôi phục có dialog tiếng Việt với xác nhận/hủy. Mở dialog hoặc Hủy không gọi
restore_job. Xóa và khôi phục đều kiểm tra quyền trước khi thực hiện.

Mapping tập trung ở dashboard/ui_labels.py. display_frame luôn sao chép trước
khi đổi nhãn cột/giá trị hiển thị. Bộ lọc và selectbox dùng format_func để vẫn
trả về enum gốc. Loại công việc đổi nhãn ở phần hiển thị. Riêng dữ liệu cấp bậc
giữ nguyên tiếng Anh từ nguồn, không dùng mapping dịch level; nhãn trường vẫn là
“Cấp bậc”. Áp dụng cho bộ lọc, biểu đồ, bảng và chi tiết việc làm. display_frame
chỉ Việt hóa tên cột level, không dịch giá trị; fallback “Không xác định” giữ nguyên.

Cập nhật local ngày 31/10/2026: bỏ LEVEL_LABELS khỏi ui_labels, market_dashboard
và job_components. Intern, Fresher, Junior, Middle, Senior, Lead, Principal,
Architect, Expert, Manager, Head, Director, Executive và All levels giữ nguyên.
Các trang cá nhân/quản trị không có mapping level riêng; bảng qua display_frame
cũng giữ nguyên giá trị. Không thêm trường level vào trang vốn chỉ hiển thị ID.
Không sửa collector/processor/normalizer, level_raw, schema hoặc dữ liệu AWS.
Source nhúng trong archive lịch sử được giữ nguyên, không được ứng dụng import.

Theo yêu cầu tiếp theo, logic nhận diện cấp bậc đã được mở rộng riêng trong bản
processor local; xem [LEVEL_RECOGNITION.md](LEVEL_RECOGNITION.md). Phần này không
dịch lại giá trị UI và chưa ghi lại dữ liệu hoặc deploy EC2.

Các tên được giữ nguyên có chủ đích:

- AWS, Amazon S3, Amazon Athena, AWS Glue, DynamoDB, CloudWatch, EC2, Streamlit,
  Nginx, HTTPS, JSON, Parquet và các định danh kỹ thuật cần tra cứu.
- Tên kỹ năng như Python, Java, SQL, Docker; tên công ty và vị trí từ ITviec.
- Mã việc làm, mã người dùng, mã lượt chạy, đường dẫn đối tượng, múi giờ và các
  mã chẩn đoán kỹ thuật không được dịch thành dữ liệu khác.
- Các giá trị USER, ADMIN, ACTIVE, DELETED, APPLIED... còn trong code và dữ liệu
  backend, nhưng được ánh xạ sang nhãn tiếng Việt tại các vị trí hiển thị đã rà soát.

Không sửa mã thư viện Streamlit. Nhãn/tooltip do chính framework hoặc trình duyệt
cung cấp không phải tài nguyên ngôn ngữ của project; không dùng JavaScript để sửa
DOM hoặc thay gói thư viện. Nút triển khai mặc định không phục vụ người dùng đã ẩn.

## File đã sửa

| File | Nội dung |
| --- | --- |
| dashboard/app.py | Tên trang, menu, tiêu đề trình duyệt |
| dashboard/auth.py | Một khu vực xác thực, chuyển form, thông báo và nhãn vai trò |
| dashboard/personal_pages.py | Nhãn trang cá nhân, trạng thái ứng tuyển, tạo người dùng |
| dashboard/job_components.py | Chi tiết việc làm, thao tác, trạng thái và cấp bậc |
| dashboard/job_management.py | Bảng/nhật ký tiếng Việt, lý do xóa, dialog khôi phục |
| dashboard/admin_monitoring.py | Chất lượng dữ liệu, trạng thái chạy, đợt thu thập |
| dashboard/market_dashboard.py | Banner, biểu đồ, bộ lọc, cấp bậc và chú thích |
| dashboard/pages/system_status.py | Trạng thái dịch vụ, chỉ số và bảng |
| dashboard/verify_deployment.py | Kiểm tra điểm vào đăng ký mới thay vì form đăng ký luôn hiện |
| tests/ui_registration_smoke.py | Kiểm thử luồng mới và tình huống tự đăng nhập chưa được |
| tests/ui_moderation_smoke.py | Kiểm thử xác nhận/hủy khôi phục trước khi thay dữ liệu |
| AUTHENTICATION.md | Cập nhật hướng dẫn luồng đăng ký local |

## File mới

- dashboard/ui_labels.py
- tests/test_ui_labels.py
- tests/ui_vietnamese_smoke.py
- docs/UI_VIETNAMESE.md

## Giữ nguyên backend

Không sửa password hashing, salt, các hàm xác thực/kiểm tra role, cơ chế ép USER
trong đăng ký công khai, schema hoặc key S3, bảng DynamoDB/Athena, IAM, systemd,
pipeline, transaction moderation và cách ghi audit. Không chạy migration hoặc
thay dữ liệu thật. update_profile được tái sử dụng, không thêm schema cho tên.

## Kiểm thử

84 unit tests đã đạt. Ba script UI đã đạt trên Streamlit thật với dữ liệu giả:

```
python -m unittest discover -s tests -p 'test_*.py'
python tests/ui_registration_smoke.py
python tests/ui_moderation_smoke.py
python tests/ui_vietnamese_smoke.py
```

Đã kiểm tra khách xem tổng quan; đăng nhập → đăng ký → quay lại; đăng ký ép USER;
USER và ADMIN đăng nhập; thử lại mật khẩu; tự đăng nhập chưa được thì giữ email;
tắt đăng ký vẫn có hiệu lực; giữ và thực hiện thao tác chờ lưu/ứng tuyển; tên hiển
thị; xóa/hủy/khôi phục/hủy; dữ liệu gốc và nhãn biểu đồ; chặn USER khỏi trang ADMIN.

Tất cả sử dụng FakeS3, control file tạm và FakeAthena. Không gọi kiểm tra triển khai
AWS thật trong lần sửa này. Cảnh báo deprecation use_container_width và cảnh báo
ScriptRunContext của môi trường AppTest vẫn xuất hiện trong log, không làm test lỗi.

## Xem trên máy

Mở project bằng VS Code, dùng Python môi trường .venv rồi chạy:

```powershell
.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```

Ứng dụng local vẫn sử dụng cấu hình dữ liệu AWS hiện có khi chạy bình thường;
chỉ các script kiểm thử phía trên dùng dữ liệu giả. Nếu app local đã chạy thì làm
mới trang để nạp giao diện. Chỉ triển khai EC2 khi người dùng yêu cầu riêng.
