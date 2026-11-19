# Tối ưu hiệu năng — chỉ local

Ngày kiểm tra: 28/10/2026. Project: E:/vn-it-job-market.

**CHỈ ĐÃ SỬA VÀ TEST TRÊN LOCAL VISUAL STUDIO CODE. CHƯA DEPLOY LÊN EC2.**
Không SSM/SSH, không chạy deploy/CloudFormation, không sửa Nginx/HTTPS/IAM/timer,
không upload source hoặc khởi động EC2. Dữ liệu thật vẫn là nguồn của ứng dụng
khi chạy bình thường; chỉ kiểm thử/benchmark dùng fixture cô lập.

## Nguyên nhân xác định trước khi sửa

- S3Store tạo Session/client mới mỗi instance; DynamoDB moderation tạo hai client
  mỗi instance. Các component tạo store nhiều lần trong cùng lượt render.
- current_user đọc accounts.json nhiều lần: thanh bên, navigation, require_role,
  personal_context và các section quản trị. Không phải tất cả đều cần một lượt GET riêng.
- Chi tiết job gọi is_saved và application, đọc cùng activity object hai lần.
- st.tabs thực thi cả ba phần quản trị, gồm hai snapshot deleted và audit, dù người
  dùng chỉ xem danh sách việc làm.
- Trạng thái hệ thống chạy lại query KPI và hai HEAD mỗi rerun, cùng vòng polling
  Athena riêng không có deadline. Query KPI đã gộp sẵn từ trước, không phải bốn query.
- Watcher gọi signature, bao gồm kiểm tra/đồng bộ S3 projection, trên mọi rerun.
- Danh sách công khai đã có BatchGet và cache Athena trước tối ưu: không có N+1
  từng job ở đó. Tuy nhiên, danh sách lớn vẫn cần nhiều batch khi có tombstone.
- Dashboard đã có hai query khi lạnh và không query lại Athena khi filter ở cache ấm.
  Không tuyên bố đã giảm một lượng query không tồn tại.

Các lời gọi mạng dư thừa là bottleneck xác định bằng code và bộ đếm. Chưa đo RTT
AWS thật nên không xếp hạng thời gian production giữa S3/Athena/DynamoDB.

## Phương pháp và kết quả đo

Dùng tests/benchmark_pages.py với AppTest thật, FakeS3/FakeDynamo/FakeAthena,
5 job, 1 job deleted, tài khoản ADMIN và độ trễ 10 ms cho mỗi lời gọi SDK giả,
kể cả khởi tạo Session/client. Các số dưới đây là một lượt rerun cache ấm trong
mô hình đó, **không phải tốc độ AWS thật, median, p95 hoặc cam kết SLA**.
Hai mốc dùng cùng fixture; benchmark cuối chạy riêng, không chạy song song tests.

| Trang | Trước (ms) | Sau (ms) | GET accounts | Tạo client |
| --- | ---: | ---: | --- | --- |
| Tổng quan (đã đăng nhập) | 409.7 | 260.1 | 2 → 1 | 6 → 0 |
| Việc làm đã lưu | 289.2 | 59.8 | 4 → 1 | 9 → 0 |
| Lịch sử ứng tuyển | 292.6 | 60.5 | 4 → 1 | 9 → 0 |
| Hồ sơ | 227.7 | 38.7 | 4 → 1 | 7 → 0 |
| Quản lý việc làm mặc định | 485.1 | 61.0 | 6 → 1 | 16 → 0 |
| Trạng thái hệ thống | 233.7 | 44.4 | 3 → 1 | 5 → 0 |
| Trạng thái thu thập | 179.0 | 41.2 | 3 → 1 | 5 → 0 |

Chi tiết số calls ở cache ấm:

- Tổng quan: Athena 0 → 0 (lạnh vẫn 2 → 2); DynamoDB GET 4 → 3,
  BatchGet 1 → 0, S3 HEAD projection 1 → 0.
- Quản lý việc làm mặc định: DynamoDB GET 7 → 3, scan 2 → 0, audit Query 1 → 0.
- Trạng thái hệ thống: Athena 1 → 0, S3 HEAD 3 → 0 (gồm một HEAD watcher chung).
- Các trang cá nhân vẫn cần một GET activity hiện tại; không báo nhầm các GET tài
  khoản là GET dữ liệu cá nhân. Số lần đọc activity ở Saved/Applications/Profile
  trong benchmark giữ nguyên 1 → 1.
- Khách chỉ duyệt tổng quan không còn đọc accounts.json, đã kiểm tra trong UI smoke.

Lượt lạnh tổng quan trước 2026.7 ms, sau 1971.0 ms. Nhập thư viện,
render Plotly và truy vấn đầu tiên vẫn tồn tại; không tuyên bố hết độ trễ cold start.
Cache tombstone lạnh có thêm kiểm tra metadata và scan; sau đó tái dùng theo revision.
Call counts là logical SDK invocations, không đo số HTTP retry bên trong botocore.
Dữ liệu đầy đủ: docs/performance_results.json; log và bản baseline gốc trong data/control/.

## Các lớp cache và ranh giới an toàn

| Loại | Cơ chế | Giới hạn |
| --- | --- | --- |
| SDK S3/Athena/DynamoDB | LRU client dùng chung theo dịch vụ/region | Tương đương resource cache; chỉ cache client thread-safe, không cache store mutable |
| Analytics/jobs/skills | st.cache_data, 300 giây như trước | Query cột rõ ràng, filter pandas local |
| Catalog quản trị | st.cache_data, 60 giây như trước | Chỉ mở trang liên quan mới đọc |
| System Status | st.cache_data, 45 giây | KPI một query và HEAD đã chuẩn hóa; không giữ network response/stream |
| Crawl JSON | st.cache_data, 20 giây, key path + mtime_ns + size | File thay đổi có key mới, không chờ TTL |
| Accounts/activity | ContextVar riêng từng render, key client + bucket + full object key | Không cache riêng tư toàn cục hoặc qua nhiều request; trả bản sao |
| Tombstone công khai | Cache set ID theo bảng/prefix/migration/revision/client, TTL 300 giây | Strong metadata trước và sau mỗi lần dùng; không cache quyền |

Các lệnh mutation, transaction, ETag, JSON key và nội dung payload không đổi.
S3 update luôn bỏ qua memo để đọc body/ETag mới mỗi lần CAS retry. Ghi thành công
chỉ invalidates object bị ảnh hưởng trong render, kể cả các client khác cùng object.
Không cache object vắng mặt theo default của một caller, không cache exceptions.
Không có StreamingBody, iterator hoặc response mạng mutable trong data cache.

## Authentication và dữ liệu riêng

- Mỗi lượt UI đã đăng nhập vẫn xác nhận accounts từ server; các component trong
  cùng lượt dùng chung bản đọc, không lấy role từ client hoặc bỏ valid_account.
- Login và thao tác nhạy cảm force fresh: kiểm tra ADMIN trong service, tạo USER,
  Save/Unsave/Apply, cập nhật trạng thái ứng tuyển và hồ sơ. Thu hồi quyền giữa lượt
  render không cho phép mutation dùng snapshot cũ.
- Logout dọn memo; request mới tạo memo mới. Bucket/prefix và user activity key
  được tách, trả deepcopy để một component không sửa dữ liệu của component khác.
- Khách không tải kho tài khoản khi chỉ xem dữ liệu. Readiness cho đăng ký vẫn
  kiểm tra khi submit, giữ điều kiện bootstrap cũ; register_user vẫn ép USER.
- PBKDF2, salt, số vòng băm, duplicate checks và pending action giữ nguyên.

## Moderation và lazy loading

- Giữ backstop DynamoDB thay vì chỉ tin view Athena đã cache: projection có thể
  chưa cập nhật hoặc query còn kết quả cũ. Luôn kiểm tra revision mạnh.
- Cache ấm kiểm tra 1.101 ID bằng hai metadata GET, không đọc từng job, không scan
  lại. Khi revision đổi, lập tức dùng key mới; race revision thì retry/fail closed.
- Scan lạnh cho ID dùng ProjectionExpression chỉ lấy job_id/status/is_deleted,
  vẫn validate control. Điều này giảm payload truyền, **không giảm RCU mỗi scan**.
- Thay tabs thực thi đồng thời bằng chọn nội dung quản trị. Audit chỉ Query khi
  chọn Nhật ký, giữ phân trang 50. Deleted detail chỉ tải khi mở đúng phần.
- Watcher vẫn kiểm tra revision mỗi 10 giây; S3 projection ổn định chỉ kiểm tra
  lại tối đa mỗi 60 giây. Revision mới hoặc pending thì sửa/thử lại ngay, không đợi 60 giây.
- Hai trang Tổng quan/Trạng thái hệ thống chỉ đọc dữ liệu khi render_page được gọi,
  không query khi import module. Những page khác vẫn lazy qua st.navigation.

## Invalidation và credential hết hạn

- Delete/Restore/Sync: clear đúng catalog/jobs/skills; revision mới loại cache
  tombstone cũ ngay. Audit/deleted detail không dùng cache cũ để trì hoãn cập nhật.
- Save/Unsave/Apply/Application/Profile: evict đúng activity object, không flush analytics.
- Nút làm mới tổng quan chỉ clear jobs/skills. Nút kiểm tra hệ thống chỉ clear status.
- SDK credentials do boto3 quản lý, không tự cache access key/token. ExpiredToken,
  ExpiredTokenException, UnauthorizedSSOTokenError, NoCredentialsError... làm evict
  SDK clients. Lần gọi kế tiếp tạo Session mới từ provider chuẩn sau khi đăng nhập AWS lại.
- Chỉ khi có lỗi credential mới hiện “Thử lại kết nối”, không khôi phục nút AWS
  thường trực đã bỏ. Flag theo dịch vụ; lỗi không bị đóng băng trong data cache.

Athena dùng chung executor, deadline 90 giây, polling lùi dần 0,6–2 giây,
FAILED/CANCELLED dừng ngay; timeout cố cancel query. SDK request timeout/retries
cũng hữu hạn, nên thời gian thực có thể vượt deadline một phần do request đang chờ.

## Profiling khi chạy local

```powershell
$env:VNJOB_PROFILE='1'
.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```

Chỉ logger vnjob.performance: tên operation cố định, duration, số calls/errors và
error type. Không log SQL, args, email, mật khẩu, hash, credentials, token hoặc response.
Không hiển thị profiling cho người dùng. Tắt bằng bỏ biến VNJOB_PROFILE và chạy lại.

## File đã sửa

- dashboard/app.py — khởi tạo/kết thúc render context, khôi phục credential có điều kiện.
- dashboard/auth.py — coalesce account reads, lazy form, fresh login và profiling.
- dashboard/s3_store.py — client chung, decoded read memo, CAS fresh và invalidation.
- dashboard/dynamo_moderation_store.py — client chung và ID-only read projection.
- dashboard/s3_moderation_store.py — dùng client chung.
- dashboard/personal_service.py, dashboard/job_actions.py, dashboard/job_admin_service.py — fresh authorization khi ghi.
- dashboard/job_components.py — đọc state một lần cho Saved/Application.
- dashboard/moderation_store.py, dashboard/personal_pages.py — membership reads theo revision.
- dashboard/job_management.py — tải theo phần đang chọn, không preload audit/deleted detail.
- dashboard/moderation_watch.py — kiểm tra revision nhẹ, giảm HEAD projection.
- dashboard/job_data.py — dùng client chung, executor có timeout/backoff.
- dashboard/market_dashboard.py — lazy render, profiling, clear cache đúng hàm.
- dashboard/pages/system_status.py — lazy render và status cache ngắn (đã chuẩn hóa tên file ngày 31/10/2026).
- dashboard/admin_monitoring.py — cache file JSON theo signature, profiling.
- dashboard/ui_labels.py — nhãn thông báo kết nối có điều kiện.
- tests/ui_moderation_smoke.py, tests/ui_vietnamese_smoke.py — cập nhật điều hướng lazy và kiểm tra khách không đọc accounts.
- AUTHENTICATION.md — bổ sung ranh giới auth cache.

## File mới

- dashboard/aws_clients.py
- dashboard/render_context.py
- dashboard/moderation_reads.py
- dashboard/system_status_data.py
- tests/benchmark_pages.py
- tests/test_performance_safety.py
- tests/ui_performance_safety.py
- docs/PERFORMANCE_LOCAL.md
- docs/performance_results.json

## Kiểm thử và bảo toàn dữ liệu

95 unit tests đạt; bốn script Streamlit/fake-client đã đạt:

```
python -m unittest discover -s tests -p 'test_*.py'
python tests/ui_registration_smoke.py
python tests/ui_moderation_smoke.py
python tests/ui_vietnamese_smoke.py
python tests/ui_performance_safety.py
```

Bao phủ đăng ký/đăng nhập/đăng xuất, USER/ADMIN, filter/tổng quan, pending Save/Apply,
trang riêng, role guards, delete/restore, audit, ETag concurrency, không lẫn user,
trả copy, default missing object, thu hồi quyền, error không cache, credential
recreation, revision invalidation/fail closed, Athena timeout/failure và import không AWS.

Không có lệnh xóa/reset/migrate hoặc ghi dữ liệu AWS thật trong task. Kiểm thử ghi
chỉ dùng FakeS3/FakeDynamo/control file tạm. Không thực hiện inventory/benchmark
production nên không tuyên bố đã xác minh lại toàn bộ object thật bằng checksum.
Schema/table/S3 key/partition/sort key, transaction và pipeline không đổi.
Các cảnh báo deprecation/ScriptRunContext trong AppTest không làm test thất bại.

## Giới hạn còn lại

- Cold Athena/network, khởi tạo Plotly và PBKDF2 vẫn có chi phí; không giảm bảo mật.
- Mỗi lượt authenticated UI vẫn cần GET tài khoản; membership vẫn cần strong metadata.
- Scan đầu revision mới vẫn đọc bảng trạng thái; chưa thêm index/schema hoặc chuyển auth.
- Saved Jobs/Applications rất lớn vẫn có nhiều component; fixture hiện chỉ một mục,
  chưa benchmark hàng nghìn mục hoặc tải đồng thời nhiều người dùng.
- Không có số đo production RTT, scan bytes/chi phí, p95 hoặc kiểm thử tải lớn.
- Bản local sẵn sàng để thử với cấu hình AWS thật hiện có; chỉ deploy khi có yêu cầu riêng.
