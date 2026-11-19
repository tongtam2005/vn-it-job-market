# Runbook vận hành và cứu hệ thống

Áp dụng sau khi deploy source mới vào /opt/vn-it-job-market. Không chạy các lệnh thay đổi trên máy thật
chỉ vì đọc tài liệu này. Quyền ADMIN website không thay thế quyền AWS/SSM.

## Kiểm tra trước khi chạy lại

1. Xem Trạng thái thu thập: run_id, thời gian cập nhật, failed_stage, batch/URL lỗi.
2. Trên EC2 qua SSM kiểm tra:

```bash
systemctl status vnjob-dashboard vnjob-pipeline vnjob-pipeline.timer --no-pager
systemctl list-timers vnjob-pipeline.timer --no-pager
journalctl -u vnjob-pipeline -n 120 --no-pager
df -h /opt/vn-it-job-market
free -m
```

3. Không chạy song song runner thủ công và cron/service khác. Không xóa current hoặc pending_commit.json.
4. Nếu status còn RUNNING nhưng tiến trình đã chết, không coi đó là đang chạy thật: đối chiếu systemctl và log.

## Xử lý theo nguyên nhân

| Hiện tượng | Xử lý |
|---|---|
| EC2 stopped | Bật EC2 bằng tài khoản AWS có quyền; timer persistent chạy bù sau boot; kiểm tra IP/HTTPS nếu IP thay đổi |
| Lỗi mạng/5xx/timeout | Chờ backoff/auto retry; hoặc ADMIN gửi quét bù; tiến độ đúng discovery <=6 giờ được dùng lại |
| 403/429 | Dừng yêu cầu, kiểm tra điều kiện truy cập nguồn và đợi; không tạo vòng retry liên tục |
| INVALID_LISTING_STRUCTURE/REPEATED_PAGE/PAGE_LIMIT_REACHED | Kiểm tra HTML/parser/phân trang ở local, test fixture mới rồi deploy bản sửa |
| Số tin giảm >40% | So sánh danh sách nguồn và baseline; không hạ guard để che một lỗi thu thập |
| AccessDenied/ExpiredToken | Kiểm tra IAM role và cấu hình; không tạo lại tài khoản USER; EC2 dùng role thay access key trong source |
| ETag conflict/pending commit checksum sai | Dừng các publisher khác, giữ journal và artifacts, đối chiếu canonical SHA/run-id; không ghi đè cưỡng bức |
| Hết disk/RAM | Kiểm tra dung lượng/log, giữ backup; tăng dung lượng/cấu hình phù hợp trước khi chạy lại |
| Giao diện lỗi | Xem journal, systemd tự retry có giới hạn; nếu đã sửa nguyên nhân, dùng lệnh restart bên dưới |

```bash
sudo systemctl reset-failed vnjob-dashboard
sudo systemctl restart vnjob-dashboard
sudo systemctl start vnjob-pipeline
```

systemctl start pipeline có thể chờ lâu. Quét lại ngày đã thành công sẽ ghi SKIPPED.
Không có tuỳ chọn force bypass qua giao diện. Nếu cần sửa dữ liệu đã publish cùng ngày, xử lý qua đợt bảo trì
có kiểm tra riêng; không xóa status để lách chống trùng.

## Cài worker và cảnh báo trong đợt deploy được cho phép

1. Giữ owner source là root, runtime data thuộc vnjob; không cho website sửa code worker.
2. Chạy `sudo bash deploy/ec2/install_recovery.sh` trong source đã kiểm tra.
3. Trong /etc/vn-it-job-market.env đặt PIPELINE_AUTO_RETRY=true nếu chấp nhận retry giới hạn.
   OPERATIONS_ACCOUNTS_KEY phải khớp prefix thật; mặc định users/accounts.json.
4. Chỉ sau khi worker hoạt động mới bật `[auth] operations_enabled=true` trong secrets.
5. Cài health.service/health.timer và template build_alerts.py bằng quy trình AWS được duyệt;
   cung cấp email nhận SNS, xác nhận subscription, thử cảnh báo trước khi dựa vào nó.
6. Kiểm tra `systemctl status vnjob-operations.timer`, gửi một yêu cầu được phép và đối chiếu
   data/control/operations/result-*.json với trạng thái dịch vụ thực tế.

## Diễn tập backup/restore

Trong cửa sổ bảo trì, tạo đường dẫn backup riêng tư (ví dụ /var/backups/vnjob), không đưa backup lên web.
Tên archive phải mới, chương trình không ghi đè archive đã tồn tại.

```bash
sudo -u vnjob .venv/bin/python deploy/ec2/backup_data.py backup /duong-dan-rieng/backup-moi.zip
sudo -u vnjob .venv/bin/python deploy/ec2/backup_data.py verify-restore /duong-dan-rieng/backup-moi.zip --destination /duong-dan-rieng/restore-thu-moi
```

Để lấy thêm tài khoản/tuyển dụng và Parquet S3, thêm `--s3-bucket TEN_BUCKET_THAT` khi backup.
Sau giải nén, so sánh số dòng, schema, checksum và đối chiếu tài khoản. Việc promote lên production là
một bước riêng có kế hoạch rollback; công cụ không tự ghi S3 hoặc đè current.

Kế hoạch bảo vệ AWS, chưa áp dụng:

```bash
.venv/bin/python deploy/ec2/configure_data_protection.py --bucket TEN_BUCKET --table TEN_BANG_MODERATION --table TEN_BANG_AUDIT
```

Chỉ thêm --apply trong đợt AWS được cho phép. S3 versioning và DynamoDB PITR phát sinh lưu trữ backup.
Khôi phục DynamoDB vào bảng mới, xác minh rồi mới thay cấu hình; không ghi đè bảng đang phục vụ.

## Kiểm tra sau phục hồi

- Lượt mới SUCCEEDED và published=true nếu đang chạy production; không chỉ nhìn DISPATCHED.
- Canonical Parquet có checksum/run-id phù hợp, Athena không tăng dòng do quét trùng.
- Dashboard đọc được, tài khoản và hồ sơ cũ còn nguyên, USER không truy cập chức năng ADMIN.
- Timer enabled/active, lịch kế tiếp đúng 02:00 Việt Nam; cảnh báo trở lại bình thường.
- Ghi người xử lý, nguyên nhân, run_id, thời gian và kết quả vào nhật ký sự cố.
