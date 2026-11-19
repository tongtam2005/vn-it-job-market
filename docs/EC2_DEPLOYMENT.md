# EC2 deployment — preparation status

> Source local cập nhật 02/11/2026, chưa deploy: pipeline có staging/journal, quét bù theo URL,
> bỏ qua lượt trùng trong ngày và timer Persistent=true. Worker phục hồi cần cài riêng.
> Xem [CRITERIA_COMPLETION.md](CRITERIA_COMPLETION.md) và [OPERATIONS_RUNBOOK.md](OPERATIONS_RUNBOOK.md).
> Các mốc IP và vận hành bên dưới là ghi nhận cũ, không xác nhận trạng thái AWS hiện tại.

## Trạng thái thực tế ngày 28/10/2026

**Cập nhật: đã mở công khai tại https://13.212.204.251 qua HTTPS.**
Xem EC2_PUBLIC_ACCESS.md cho chứng chỉ IP, lịch gia hạn và stack mở cổng 80/443.
Các mô tả private/bootstrap bên dưới là cấu hình ban đầu và cách truy cập dự phòng.

- Đã tạo EC2 `i-0e6d841407d7baa32`, Singapore, t3.small, Ubuntu 24.04 LTS,
  ổ gp3 30 GiB mã hóa. Hai health checks OK. CPU credits Standard.
- CloudFormation stack: `vn-it-job-market-ec2`. Không có inbound rule; IMDSv2 required.
- Dashboard chạy bằng systemd, đã kiểm tra S3/Athena bằng IAM Role: không lỗi app,
  5 metrics và 1 bảng, form đăng ký hiện đầy đủ. Không chép AWS login cache lên máy.
- Truy cập riêng trên máy Windows hiện tại: http://127.0.0.1:18501 qua tunnel SSM.
  Tunnel chỉ phục vụ máy mở kết nối; website chưa được công khai qua domain/HTTPS.
- Công cụ SSM portable lấy từ AWS, chữ ký Amazon hợp lệ; nằm trong data/tools/,
  không cài vào Program Files. Mở lại bằng deploy/ec2/open_private.ps1 khi cần.
- Baseline 841 job đã chuyển sang EC2 sau khi kiểm tra chứa đủ 822 ID đang công khai;
  19 ID bổ sung chưa có trong Parquet cũ. Backup baseline nằm ở prefix deploy/ec2/seed/.
- Cleaning và Parquet trên Ubuntu đã kiểm tra đủ 841 dòng, chưa xuất bản từ bước smoke.
- Lượt crawl đầu tiên SUCCEEDED: 27/27 batch, 660 job crawl, 848 job current,
  đã xuất bản Parquet lên S3. Run ID: 20261028T101436Z-5b06686c.
  Script activate_pipeline.sh đã bật timer 02:00 sau khi pipeline và kiểm tra
  dashboard thành công. Lượt đầu chạy khoảng 33 phút. Đọc trạng thái mới nhất bằng
  `python deploy/ec2/status.py`; không suy ra đã bật lịch chỉ từ việc EC2 đang chạy.
- Athena sau xuất bản: 848 total / 848 ACTIVE / 848 public; 0 trùng job_id,
  0 thiếu title, 0 thiếu company và 0 job deleted lọt ra public. Đây là số liệu
  tại thời điểm kiểm tra, không phải số lượng cố định hoặc chứng nhận toàn bộ dữ liệu đúng.
- Worker projection chạy mỗi 2 phút, độc lập với dashboard, đã kiểm tra sync thành công.
- CloudWatch Agent đã gửi log thật vào /vn-it-job-market/ec2, retention 14 ngày.
  Alarm vn-it-job-market-pipeline-failed hiển thị trên Console, chưa có email/SNS.
- 82 tests offline đã đạt; chưa có kết quả đo tải lớn hay kiểm thử reboot trong lúc crawl.
- IAM simulation xác nhận state Put/Update và audit Put được phép trong transaction;
  audit Update và các lần Put trực tiếp ngoài transaction bị chặn. Không sửa job thật
  để thử quyền moderation.

Lỗi mirror Ubuntu trong lần boot đầu đã được khôi phục bằng repository chính.
cloud-init vẫn lưu lỗi lịch sử; ứng dụng/systemd đã được kiểm tra riêng sau khôi phục.
Các script cài đặt hiện tại đã cập nhật nguồn repository và retry.

Prepared 28/10/2026. Check data/control/ec2_deployment.json for actual provisioning status.

User chose Singapore, a 2 GiB budget instance and daily crawl at 02:00 Vietnam time.
The timer uses 19:00 UTC (the preceding UTC day), independent of host timezone.

## Proposed first deployment

- Ubuntu 24.04 LTS, x86_64, t3.small (2 vCPU / 2 GiB), 30 GiB gp3 encrypted EBS.
- One public subnet with Internet Gateway route, no NAT Gateway or load balancer.
- Instance profile for existing S3, Glue, Athena, DynamoDB and SSM permissions.
- Require IMDSv2. Use SSM for management; no inbound SSH or public port 8501.
- Keep web access private through SSM until a domain/HTTPS is configured. Default
  Nginx denies application access and only exposes /healthz. Do not enable public
  password login over plain HTTP.
- Configure T3 CPU credit mode consciously; unlimited can add surplus credit fees.
- No new account database, bucket, Athena table or moderation migration is needed.

Price checked via AWS Pricing API: t3.small Linux/shared Singapore is USD 0.0264/hour,
approximately USD 19.27 for 730 hours of compute alone; gp3 is USD 0.096/GiB-month.
30 GiB gp3 + one IPv4 at USD 0.005/hour brings baseline to USD 25.80/month. S3,
Athena, DynamoDB, logs, transfer, taxes and domain are additional. USD 30–40/month
is a planning budget for small usage, not a cap. Billing alert does not stop usage.

## Build and install

On Windows: `python deploy/ec2/build_release.py` creates `data/releases/ec2-source.tar.gz`.
It excludes local credentials, .venv, actual secrets.toml, runtime control and user data.
Upload this archive through a scoped deployment mechanism (e.g. S3 + SSM), extract
into `/opt/vn-it-job-market`, then run `sudo bash deploy/ec2/install.sh` there.
Never copy the Windows virtual environment or AWS login cache.

Installer only supports Ubuntu 24.04, installs dependencies and registers systemd.
It preserves existing secrets.toml and runtime env. Dashboard starts on loopback
8501; Nginx application access defaults to denied. Daily pipeline timer is NOT enabled automatically.
No AWS resource provisioning or security group changes occur in install.sh.

## Required checks before pipeline publication

1. Confirm IAM role identity using STS without credentials from a user's home directory.
2. Verify the existing Athena table LOCATION and all objects scanned by that prefix.
3. Seed `/opt/vn-it-job-market/data/current/itviec/current_jobs.json` from the
   verified current pipeline state, preserving job_id/first_seen/history continuity.
   Do not fabricate an empty seed. Existing history remains in its original storage.
4. As root, set ownership of seeded data to vnjob; preserve history as separate backup.
5. Run `sudo systemctl start vnjob-pipeline` with PIPELINE_PUBLISH=false first.
6. Inspect `journalctl -u vnjob-pipeline` and `data/runs/<run_id>/status.json`.
7. Verify clean counts/schema/Parquet and memory use while dashboard is running.
8. Set PIPELINE_PARQUET_KEY to the existing canonical Parquet key ONLY AFTER
   confirming the analytics/itviec/ prefix contains exactly that one Parquet object.
   Runner refuses an unverified multi-file layout; do not delete files to bypass it.
9. Enable PIPELINE_PUBLISH=true in `/etc/vn-it-job-market.env`, then run manually
   and verify Athena/public job counts before enabling the daily timer.

Runner requires every batch complete and zero failures, rejects stale batch files,
validates discovery association and duplicate IDs. All batches are collected before
current is merged. Job absence NEVER expires a job: discovery may be truncated;
full-snapshot expiry is deliberately not enabled. This retains existing semantics
and needs a separate verified source-coverage design for automated expiry.

Run artifacts are stored outside Athena's scan prefix under pipeline-runs/<run_id>/.
This includes raw batches, new history, current, clean and Parquet snapshots; the
existing root raw/history prefixes are not deleted or bulk-synchronized. The only
canonical analytics object replaced is analytics/itviec/current_jobs.parquet.
Initial published Parquet is backed up under deploy/ec2/backups/; exact key is
recorded as initial_parquet_backup_key in the local deployment state. Disable the
pipeline timer and review version/counts before any deliberate rollback.
Publication replaces the verified existing Parquet object using its original ETag.
No bulk delete and no raw/history deletion. No atomic transaction spans local
current/history, run artifacts, and Parquet publication. If processing/publication
fails, local current may already have advanced; inspect status before retrying.
Host lock protects this runner on one EC2 only; stop manual/other-host publishers
before activation. Compare-and-swap on Parquet rejects conflicting publication.

## Enable schedule only after successful manual verification

```
sudo systemctl enable --now vnjob-pipeline.timer
systemctl list-timers vnjob-pipeline.timer
sudo systemctl disable --now vnjob-pipeline.timer
journalctl -u vnjob-dashboard -n 100
journalctl -u vnjob-pipeline -n 100
```

systemd avoids overlapping starts of the same service; runner also uses flock.
Type=oneshot reports `activating` while the pipeline command is running; that is
not itself an error. ExecStopPost reports abnormal timeout/OOM exits to the log alarm.
Persistent=false means missed schedules during downtime are skipped, avoiding a
surprise crawl immediately after boot. EC2 must be running at the scheduled time.
Pipeline has low CPU/I/O priority, but no guarantee against memory pressure. Measure
on 2 GiB before enabling; resize or separate jobs if OOM/latency appears.

## Provisioning validation

- Provision instance profile and runtime/pipeline IAM, instance, network rules using
  generated deploy/ec2/stack.json. AWS validate_template succeeded; IAM validation
  reported no errors/security warnings (one redundant-statement suggestion from
  composing existing policies). Template has no inbound ports and Standard CPU
  credits to avoid surplus credit fees. Existing data services are not resources
  in this stack and are not deleted when the stack is removed.

## Remaining operational work

- Public HTTPS by IP is now active; a stable domain/Elastic IP remains optional future work.
- Initial full crawl has completed. For later failed runs, inspect CloudWatch and
  run status before retrying. An enabled daily timer remains enabled after a later
  run fails; it does not retry in a tight loop and will run again at the next schedule.
- Add billing budget alerts, disk/stale-data monitoring and backup recovery drill.
- Exercise reboot, dashboard restart, missed schedule, partial crawl and S3 conflict.
- Existing account/session limitations from AUTHENTICATION.md still apply.

Monitoring is configured by configure_monitoring.py outside the initial CF stack:
log group, metric filter, alarm and EC2CloudWatchLogs inline role policy. Review these
explicitly when removing the deployment; remove that extra inline policy before
deleting the CF role/stack. Do not delete the existing data bucket or DynamoDB tables.
CloudWatch log rotation uses copytruncate; small duplication/loss at rotation is
possible. Local status.json and S3 run artifacts remain the structured run records.

Offline tests check runner gates and regressions. Actual Linux checks additionally
verified systemd units, Nginx, health, live dashboard, clean/Parquet, SSM, and log delivery.

## Cập nhật bản tối ưu local lên EC2 — 28/10/2026

Theo yêu cầu mới, đã bật lại EC2 và triển khai bản source local (gồm tối ưu hiệu năng và giao diện). IP sau stop/start là https://13.212.204.251. Đã cấp lại chứng chỉ cho IP mới, reload Nginx và restart dashboard. Không chạy lại installer, không reset/migrate dữ liệu hoặc chạy crawl thủ công.

- Backup source trước cập nhật: `/opt/vn-it-job-market/data/releases/backup-20261028T151309Z.tar.gz`.
- Live AppTest với AWS: 0 exception, 0 error, 5 metric, 1 bảng; ADMIN đã sẵn sàng và lối vào đăng ký hiển thị.
- Bên ngoài EC2: HTTPS 200, health 200, HTTP 301, WebSocket 101; TLS xác thực thành công.
- Dashboard/Nginx, pipeline timer, projection timer và certificate timer active; các timer enabled. Pipeline vẫn theo lịch 02:00 giờ Việt Nam.
- SHA256 app.py, aws_clients.py và render_context.py khớp source local. Release SHA256 và command IDs được ghi trong data/control/ec2_deployment.json.
- Số đo trong PERFORMANCE_LOCAL.md vẫn là benchmark mô phỏng trước triển khai; chưa đo tải/RTT production.
