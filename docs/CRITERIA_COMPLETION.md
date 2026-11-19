# Hoàn thiện thu thập, tuyển dụng và phục hồi — 02/11/2026

> Sau đợt cleanup cùng ngày: gỡ snapshot lịch sử phụ không còn consumer; giữ history sự kiện,
> pipeline/quét bù và các chức năng vận hành. Test hiện hành: 145 unit + 7 UI + clock PASS.
> Xem [UNUSED_CODE_CLEANUP.md](UNUSED_CODE_CLEANUP.md) để biết các module đã xóa/đổi tên.

Trạng thái: triển khai source local, kiểm thử offline. Chưa deploy EC2, chưa chạy crawler thật,
chưa gửi email, chưa cập nhật IAM/S3/DynamoDB thật. Các cấu hình service bên dưới chỉ có hiệu lực
sau một lần triển khai được chủ dự án yêu cầu. Không coi các test giả lập là nghiệm thu AWS live.

## 1. Thu thập đầy đủ trong phạm vi nguồn cho phép

- Discovery đi qua các trang cho tới ItemList rỗng hợp lệ. Không còn dừng cố định ở trang 33.
- Kiểm tra lại trang đầu sau khi duyệt để phát hiện nguồn đổi thứ tự trong lúc phân trang; nếu thay đổi, lượt đó chưa được công nhận đầy đủ.
- Giới hạn an toàn mặc định 500 trang (`CRAWL_MAX_PAGES`). Chạm giới hạn, trang lặp, HTML thiếu
  cấu trúc, lỗi HTTP đều không được đánh dấu đủ dữ liệu. Không tự vượt chặn 403/429.
- Canonical URL bỏ query/fragment/trailing slash, chỉ chấp nhận HTTPS đúng host itviec.com và /it-jobs/.
- Lỗi mạng/5xx được thử lại tối đa hai lần với backoff; 403/429 dừng để người vận hành kiểm tra.
- Pipeline từ chối discovery giảm dưới 60% mức cao nhất của tối đa bảy lượt thành công gần nhất.
  Đây là tín hiệu cần kiểm tra, không tự suy diễn rằng thị trường giảm hay tự xóa tin.
- `coverage_checked` chỉ xác nhận duyệt các trang tìm kiếm lúc quét. Không thể cam kết thấy một tin
  xuất hiện rồi mất giữa hai lần quét, hay dữ liệu nguồn không cung cấp. Không gắn snapshot_complete=True.

## 2. Chống trùng và quét bù

- Giữ nguyên thuật toán job_id và hợp đồng schema. Current upsert theo job_id: NEW/UPDATED/UNCHANGED.
- Discovery loại URL trùng; pipeline kiểm tra trùng ID trong batch và giữa các batch.
- Cache kết quả từng URL dưới data/control/crawl/<discovery-sha256>.json; ghi atomic, chỉ dùng lại
  thành công của đúng discovery tối đa sáu giờ. Lỗi vẫn được lưu để chẩn đoán/quét lại.
- Discovery đã kiểm tra có thể dùng lại cùng ngày Việt Nam, tối đa sáu giờ. Không dùng kết quả ngày cũ.
- Lượt đã SUCCEEDED trong cùng ngày và cùng chế độ publish/dry-run sẽ SKIPPED. Không quét lại toàn bộ
  vì nhấn nút nhiều lần. Lượt thất bại có thể chạy bù. Khóa flock chặn chạy chồng trên một máy.
- Mỗi ngày vẫn kiểm tra tin cũ để nhận thay đổi; không chỉ lấy posted_date hôm nay vì sẽ bỏ mất cập nhật.
- Tin đăng lại với ID khác vẫn là tin khác. Không gộp bằng tiêu đề vì có thể gộp nhầm vị trí thật.
- Deadline nguồn ISO hợp lệ đã qua được đánh EXPIRED, giữ bản ghi, ghi sự kiện có lý do
  EXPLICIT_SOURCE_DEADLINE. Ngày không có timezone nhưng có giờ là mơ hồ, không tự suy diễn.
  Tin không thấy trong lượt quét không tự hết hạn. Tin mở lại với hạn mới được ACTIVE khi quan sát lại.

## 3. Công bố và khôi phục khi gián đoạn

- Sync, clean, Parquet chạy trong data/runs/<run_id>/staged; lỗi trước công bố không đổi current/clean/Parquet đang dùng.
- Kiểm tra số dòng trước publish. Artifact lượt chạy nằm ngoài analytics/itviec/ để Athena không đếm trùng.
- Trước thay canonical S3, tạo pending_commit.json và backup file local sẽ thay. Canonical dùng ETag CAS,
  metadata SHA256/run-id. Không dùng ghi đè mù để giải quyết xung đột publisher.
- Sau S3 commit mới promote local. Nếu bị gián đoạn, lần sau kiểm tra checksum + metadata rồi replay
  journal. Kiểm tra toàn bộ staged files trước khi thay file đầu tiên. Các file được replace atomic riêng lẻ.
- Đây không phải transaction đồng thời qua nhiều dịch vụ. Journal giúp phục hồi trạng thái nhất quán;
  reader local có thể thấy trạng thái trung gian trong lúc promote. Dashboard production dùng canonical S3/Athena.
- Giữ journal nếu có publisher khác hoặc checksum sai; ADMIN cần điều tra, không xóa journal để ép chạy.

## 4. Các đối tượng và chức năng hiện tại

Cổng tuyển dụng đã được gỡ khỏi menu và xóa cả source/test riêng theo yêu cầu ngày 02/11/2026.
Không còn luồng đăng ký doanh nghiệp, duyệt doanh nghiệp/tin riêng hoặc gửi hồ sơ qua cổng này.

| Đối tượng | Chức năng còn hoạt động |
|---|---|
| Khách | Dashboard thị trường ITviec, bộ lọc, danh sách và chi tiết việc làm |
| USER/sinh viên IT | Lưu việc làm, theo dõi ứng tuyển ITviec, hồ sơ cá nhân và đổi mật khẩu |
| ADMIN | Quản lý USER, moderation việc làm, Data Quality, trạng thái hệ thống/thu thập và công cụ phục hồi |
| Công ty tuyển dụng | Có thể xem thông tin thị trường công khai; không có luồng đăng tin riêng |

Không thay tài khoản/role hoặc dữ liệu cá nhân hiện có. Không xóa dữ liệu AWS trong đợt gỡ source này.

## 5. Lưu trữ

| Dữ liệu | Nơi / định dạng |
|---|---|
| Raw, current, clean, history | data/{raw,current,clean,history}/itviec/, JSON |
| Tiến độ URL và vận hành | data/control/crawl/ và operations/, JSON |
| Staging và backup trước promote | data/runs/<id>/{staged,backup}/, JSON + Parquet |
| Snapshot lượt publish | S3 pipeline-runs/<id>/, JSON + Parquet |
| Phân tích thị trường | S3 analytics/itviec/current_jobs.parquet, Parquet; Athena truy vấn |
| Tài khoản/cá nhân | S3 users/accounts.json, users/activity/*.json |
| Moderation Phase 3 | Các bảng DynamoDB hiện có, không đổi schema |

Không cài quy tắc xóa dữ liệu tự động. Dung lượng run/raw tăng theo thời gian: theo dõi disk alarm,
chỉ lập kế hoạch lưu trữ/xóa sau khi có backup đã diễn tập và chính sách lưu giữ được chốt.

## 6. Lịch, tự phục hồi và thao tác ADMIN

- Lịch giữ 02:00 Việt Nam. Persistent=true: khi máy bật lại, systemd chạy một lượt bù đã bỏ lỡ;
  không tái tạo từng ngày lịch sử bị mất. EC2 đang tắt không thể tự thu thập dữ liệu.
- Worker mỗi phút xử lý hai lệnh cố định: quét bù, restart dashboard. Form không nhận shell command.
- Website không có sudo và không tự chạy systemctl. Worker kiểm tra lại ADMIN/disabled trên S3,
  tuổi yêu cầu <=15 phút, allowlist, ghi kết quả. DISPATCHED không đồng nghĩa pipeline đã thành công.
- Một yêu cầu pending tại một thời điểm. Nếu worker chết sau khi nhận lệnh, ghi trạng thái chưa rõ
  và không tự lặp thao tác restart.
- Auto retry opt-in PIPELINE_AUTO_RETRY=true: lỗi mạng/timeout/5xx, >=30 phút, tối đa ba lượt/ngày;
  không retry vô hạn, không tự retry chặn nguồn, parser lỗi, checksum sai, quyền AWS hoặc ETag conflict.
- auth.operations_enabled mặc định false; bật chỉ sau khi worker được cài và kiểm thử trên EC2.
- Nếu website chết hoàn toàn, dùng SSM/console và runbook; nút trên website không thể tự cứu một máy đã tắt.

## 7. Backup và bảo vệ dữ liệu

- backup_data.py tạo ZIP có manifest SHA256, không lấy secrets/source credentials. CLI backup lấy lock
  pipeline Linux. Tuỳ chọn --s3-bucket đọc thêm users/* và canonical Parquet; không ghi S3.
- verify-restore chỉ giải nén vào thư mục mới chưa tồn tại, kiểm checksum và chặn đường dẫn thoát thư mục.
  Không tự ghi đè current hay tài khoản production. Backup chứa thông tin cá nhân: lưu ở nơi riêng tư.
- S3 snapshot nhiều object không phải point-in-time toàn kho; nếu cần bản sao nhất quán, tạm dừng thao tác
  tài khoản/tuyển dụng trong cửa sổ bảo trì. DynamoDB phục hồi bằng PITR vào bảng mới rồi đối chiếu.
- configure_data_protection.py mặc định chỉ in kế hoạch; --apply bật S3 versioning và PITR cho các bảng chỉ định.
  Không thay lifecycle/bucket policy hay xóa object. Có chi phí backup/storage, chưa kích hoạt AWS.
- Health/SNS template hiện có theo dõi lỗi pipeline, RAM/disk/stale publication. Chưa xác nhận email nhận
  cảnh báo và subscription; phải cấu hình/xác nhận khi triển khai. Không cần SES để SNS gửi cảnh báo quản trị.

## 8. Kiểm thử và nghiệm thu

Tests hiện hành: tests/test_completion.py và các bộ UI cho dashboard, tài khoản, moderation, Data Quality; test Cổng tuyển dụng đã được xóa.
Tất cả dùng dữ liệu giả/thư mục tạm, không crawl nguồn thật và không thay dữ liệu AWS.
Kết quả chạy cuối ghi trong docs/completion_validation.txt.

Nghiệm thu EC2 còn phải làm khi được phép deploy: cài worker/timer, cấu hình ops và retry, cấp quyền S3
đúng prefix nếu IAM đang giới hạn, bật protection/alarms, xác nhận SNS, chạy một lượt crawler thật,
đối chiếu coverage/current/Athena, thử reboot/chạy bù và kiểm tra phục hồi trong môi trường thử nghiệm.

Hướng dẫn thao tác: [OPERATIONS_RUNBOOK.md](OPERATIONS_RUNBOOK.md).
