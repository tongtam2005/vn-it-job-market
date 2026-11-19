# Authentication và dữ liệu người dùng trên S3

> Cập nhật local 02/11/2026: đã gỡ Cổng tuyển dụng và toàn bộ source/test riêng theo yêu cầu. Tài khoản USER/ADMIN, hồ sơ, việc làm đã lưu và theo dõi ứng tuyển ITviec tiếp tục hoạt động.

> Cập nhật local 01/11/2026: đã thêm đổi mật khẩu, khóa/mở USER, thu hồi phiên, snapshot việc làm và luồng email opt-in chưa bật. Xem `docs/IMPROVEMENTS_LOCAL.md` để biết trạng thái mới; các phần bên dưới mô tả lịch sử triển khai và giới hạn ở thời điểm tương ứng. IP ghi trong tài liệu cũ không xác nhận địa chỉ EC2 hiện tại.

Dashboard luôn public. USER có Việc làm đã lưu, Lịch sử ứng tuyển và Hồ sơ cá nhân. ADMIN có thêm System Status và Quản lý tài khoản. Mọi trang riêng đều kiểm tra quyền trong code trước khi đọc/ghi dữ liệu. Guest có thể tự đăng ký USER; ADMIN vẫn tạo được USER qua trang Quản lý tài khoản.

## Cấu trúc lưu trữ

Bucket: `vn-it-job-market-data-381924757765-ap-southeast-1-an`

- `users/accounts.json`: username, user_id, email, role, enabled, password_hash, created_at.
- `users/activity/<sha256-user-id>.json`: saved jobs, applications và profile của một tài khoản.

Không lưu mật khẩu plaintext. Mật khẩu dùng PBKDF2-HMAC-SHA256, salt ngẫu nhiên, 600.000 vòng. Hồ sơ không cho người dùng sửa role, user_id hoặc thông tin đăng nhập. Tài khoản và quyền được kiểm tra lại phía server; S3 không truy cập được thì không cấp quyền dựa trên session cũ.

Dữ liệu job và logic Athena/S3/Glue của pipeline giữ nguyên. Các trang cá nhân chỉ lưu job_id và thông tin nghiệp vụ; nút Xem job đưa về Dashboard để lấy dữ liệu từ Athena. Nếu job đã biến mất, lịch sử vẫn tồn tại nhưng Dashboard thông báo không còn tin đang tuyển. Chưa lưu toàn văn mô tả job hoặc bản sao job trên kho người dùng.

## Thiết lập AWS

1. Bucket/prefix `users/` phải riêng tư. Kiểm tra S3 Block Public Access và bucket policy trước khi khởi tạo tài khoản. Mã không tự thay đổi bucket policy hoặc ACL.
2. Cấp IAM policy trong `config/user_data_iam_policy.json` cho danh tính chạy ứng dụng. Đây là phần quyền bổ sung cho dữ liệu người dùng, không thay thế quyền Athena/S3 hiện có. Nếu bucket policy yêu cầu SSE-KMS thay vì AES256, cần điều chỉnh cấu hình mã hóa và quyền KMS trước khi dùng.
3. AWS credentials theo cơ chế chuẩn boto3: local dùng AWS profile/environment, EC2 dùng IAM role. Không đưa Access Key, Secret Key hoặc mật khẩu vào source/chat. Không cần cấp quyền S3 trực tiếp cho tài khoản USER trên website.
4. Dùng phiên bản boto3 trong requirements để hỗ trợ IfMatch/IfNoneMatch. Mỗi cập nhật dùng điều kiện ETag và thử lại tối đa 5 lần khi xung đột; không ghi đè mù toàn bộ dữ liệu của phiên khác.

Tài liệu AWS: https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html

## Chạy từ thư mục gốc

```powershell
python -m pip install -r requirements.txt
Copy-Item .streamlit/secrets.toml.example .streamlit/secrets.toml
python dashboard/bootstrap_admin.py
python -m streamlit run dashboard/app.py
```

Nếu secrets.toml đã có thì chỉnh phần `[auth]` thay vì ghi đè cấu hình khác:

```toml
[auth]
backend = "s3"
allow_registration = true
s3_bucket = "vn-it-job-market-data-381924757765-ap-southeast-1-an"
s3_prefix = "users/"
```

Công cụ bootstrap hỏi tên ADMIN, email và mật khẩu qua terminal; mật khẩu không hiển thị và chỉ hash được upload. Công cụ chỉ tạo ADMIN đầu tiên khi kho tài khoản chưa có tài khoản, không ghi đè tài khoản hiện tại. Sau đó đăng nhập ADMIN → Quản lý tài khoản → tạo USER.

Cấu hình secrets cũ vẫn được hỗ trợ bằng `backend = "secrets"` để tương thích; muốn dùng S3 phải chuyển sang `backend = "s3"
allow_registration = true`. Không có tự động di chuyển tài khoản secrets/SQLite cũ lên S3; dữ liệu cũ được giữ nguyên trên đĩa. Nếu đã có dữ liệu thật, cần kế hoạch chuyển giữ nguyên user_id trước khi tạo lại tài khoản để lịch sử không bị tách khỏi người dùng.

## Luồng sử dụng

Guest xem biểu đồ, bộ lọc, danh sách và thông tin job. Chọn job → Lưu/Ứng tuyển → mở Login ở sidebar → đăng nhập → xác nhận thao tác đang chờ. Job được giữ khi đăng nhập và khi đổi bộ lọc. Logout xóa trạng thái cá nhân khỏi session.

Saved Jobs không trùng user_id/job_id. Bỏ lưu chỉ tác động tài khoản hiện tại. Ứng tuyển tạo APPLIED; bấm lại giữ nguyên application_id, applied_at và trạng thái đã cập nhật. Link ITviec chỉ cho người dùng tự hoàn tất hồ sơ, hệ thống không gửi CV hoặc submit form. Lịch sử cho cập nhật SAVED, APPLIED, INTERVIEW, REJECTED, ACCEPTED; không tự đồng bộ trạng thái từ ITviec.

Profile lưu tên hiển thị và giới thiệu. Email đăng nhập, username và role hiển thị chỉ đọc. Phiên dùng session_state nên tải lại trình duyệt/mở phiên mới có thể cần đăng nhập lại. Giới hạn đăng nhập chỉ trong phiên; quản lý phiên tập trung là hướng hoàn thiện sau này. Tài khoản hiện vẫn lưu trên S3 theo lựa chọn của dự án. Chưa có đổi/quên mật khẩu hoặc xác minh email.

## Kiểm thử

```powershell
python -m unittest discover -s tests -p 'test_*.py' -v
```

Tests offline kiểm tra password, phân quyền, tách user, dữ liệu bền qua instance, chống trùng, trạng thái, S3 AccessDenied và xung đột ghi đồng thời. Chúng không xác nhận IAM, bucket policy hoặc kết nối AWS thực tế.

Kiểm tra sau khi triển khai: Guest vẫn xem Dashboard; USER bị chặn trang admin; ADMIN tạo USER rồi USER đăng nhập được; lưu/ứng tuyển xuất hiện sau phiên mới; hai tài khoản không thấy dữ liệu nhau; đổi trạng thái/hồ sơ lưu trên S3; mô phỏng mất quyền S3 phải từ chối thao tác cá nhân và giữ Dashboard public.

## Đặt lại mật khẩu ADMIN đã tồn tại

Nếu bootstrap báo đã có tài khoản, dùng công cụ khôi phục cục bộ (cần AWS credentials có quyền đọc/ghi users/accounts.json):

```powershell
python dashboard/reset_admin_password.py --username YOUR_ADMIN --email YOUR_EMAIL
```

Công cụ xác minh username/email và role ADMIN, hỏi mật khẩu mới ít nhất 8 ký tự, tự cho nhập lại khi không khớp. Chỉ thay password_hash và password_changed_at; giữ nguyên user_id, role, email và dữ liệu cá nhân. Công cụ này không được đưa lên giao diện website. Sau khi đổi mật khẩu, đăng xuất rồi đăng nhập lại bằng mật khẩu mới.


## Tự đăng ký USER

Khách mở Đăng nhập ở thanh bên → Đăng ký ngay trong cùng khu vực → nhập email, mật khẩu tối thiểu 8 ký tự, xác nhận mật khẩu và tên hiển thị tùy chọn → Tạo tài khoản. Nút Quay lại đăng nhập chuyển về form đăng nhập; chỉ một form hiển thị tại một thời điểm. Email đầy đủ là tên đăng nhập; không cần tạo username riêng. Tài khoản được lưu trên S3 với role USER cố định và tự đăng nhập khi xác thực thành công. selected_job_id/pending_action được giữ để tiếp tục Lưu/Ứng tuyển. Không có lựa chọn ADMIN trong luồng đăng ký.

Email không được trùng với tài khoản đã có (so sánh email không phân biệt hoa thường); kiểm tra nằm trong cập nhật S3 có điều kiện để tránh hai phiên đăng ký trùng. Mật khẩu chỉ lưu dạng hash. Email hiện chưa được xác minh qua thư. Có thể tắt tự đăng ký bằng `allow_registration = false` trong phần `[auth]`; ADMIN vẫn tạo USER được. Giới hạn đăng ký trong phiên: chờ 5 giây giữa các lần thử, 60 giây sau khi tạo thành công.

Tài khoản cũ (gồm ADMIN) có thể đăng nhập bằng email đã lưu; user_id, khóa tài khoản và dữ liệu cá nhân không thay đổi. Username cũ vẫn được hỗ trợ để tương thích.


## Phiên AWS hết hạn

Nếu cả S3 và Athena báo ExpiredToken/ExpiredTokenException thì cần gia hạn phiên AWS, không cần tạo lại tài khoản website hoặc đổi mật khẩu. Trên máy đang chạy ứng dụng:

```powershell
& "$env:LOCALAPPDATA\Programs\Amazon\AWSCLIV2\aws.exe" login --profile default --region ap-southeast-1
```

Hoàn tất đăng nhập trong trình duyệt, quay lại ứng dụng và bấm **Kết nối lại AWS** trên sidebar. Nút này xóa cache kết nối/dữ liệu của Streamlit rồi tải lại; không ghi/xóa dữ liệu S3 hoặc thay đổi pipeline.

Tài liệu AWS: https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in-troubleshoot.html

## Job moderation

ADMIN có Job Management, Deleted Jobs, Data Quality và Crawl Status. Xóa job là soft delete với xác nhận, lý do và audit; quyền được kiểm tra trong service. Hiện trạng thái moderation và audit nằm trên DynamoDB; S3 control/moderation/job_moderation.json là snapshot schema 2 phục vụ Athena. Tài khoản và dữ liệu cá nhân vẫn trên S3 users/. Xem docs/SOFT_DELETE_PHASE3.md để biết kiến trúc và cách kiểm thử.

## Moderation Phase 2 — giai đoạn trước

Trong Phase 2, control Delete/Restore và audit được lưu ở S3 `control/moderation/job_moderation.json`. Nguồn chính hiện tại đã chuyển sang DynamoDB ở Phase 3. Dashboard đọc Athena active views, backend vẫn kiểm tra control trước Save/Apply. Tài khoản và dữ liệu cá nhân tiếp tục ở `users/`. Xem docs/SOFT_DELETE_PHASE2.md để biết migration, IAM và cách thêm host chạy app.


## Moderation Phase 3 đã kích hoạt

Control và audit chuyển sang hai bảng DynamoDB, ghi cùng transaction. S3 control hiện là snapshot schema 2 phục vụ Athena; tài khoản và dữ liệu cá nhân vẫn trên S3 users/. Audit có phân trang, bảng có PITR và Deletion Protection. Xem docs/SOFT_DELETE_PHASE3.md để biết cấu hình, migration và giới hạn đồng bộ projection.


## Triển khai EC2

Dashboard hiện công khai qua HTTPS tại https://54.169.77.181; không cần tunnel trên máy người xem. Xem docs/EC2_PUBLIC_ACCESS.md về chứng chỉ IP và tự gia hạn.

Ứng dụng đã được cài lên EC2 bằng IAM Role, không dùng AWS login cache của máy cá nhân. Hướng dẫn truy cập riêng, lịch pipeline 02:00 giờ Việt Nam, CloudWatch và các phần cần hoàn thiện nằm trong docs/EC2_DEPLOYMENT.md. Trạng thái kích hoạt lịch được kiểm tra bằng deploy/ec2/status.py.


## Giao diện tiếng Việt — bản local

Các nhãn vai trò, trạng thái, thao tác và lý do xóa được ánh xạ trong dashboard/ui_labels.py. Backend vẫn dùng nguyên enum, schema và S3 key. Xem docs/UI_VIETNAMESE.md cho phạm vi chỉnh sửa và kiểm thử. Bản thay đổi này chỉ ở local; chưa triển khai lên EC2.


## Tối ưu đọc tài khoản — bản local

Accounts/activity chỉ được gộp trong cùng một lượt render bằng ContextVar, không cache quyền qua nhiều request hoặc chia sẻ dữ liệu riêng bằng cache toàn cục. Login và các thao tác ghi/ADMIN nhạy cảm đọc lại quyền mới; CAS luôn đọc body/ETag mới mỗi retry. Xem docs/PERFORMANCE_LOCAL.md và docs/performance_results.json. Chưa triển khai tối ưu này lên EC2.
