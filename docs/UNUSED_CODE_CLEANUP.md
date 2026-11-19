# Dọn code không còn sử dụng — 02/11/2026

Đã rà soát source local, navigation, import Python kể cả import trong hàm, đường dẫn
importlib/subprocess, cấu hình systemd, script thủ công, CI, exporter, CSS và dependency.
Chỉ xóa phần đã có bằng chứng không còn phục vụ chức năng hiện tại. Không chạy crawler,
không gọi AWS, không deploy EC2 hoặc thay cấu hình dịch vụ thật.

## Đã xóa

| File | Lý do |
|---|---|
| dashboard/historical_page.py | Trang Xu hướng lịch sử đã bị gỡ khỏi navigation theo yêu cầu |
| dashboard/historical_analysis.py | Chỉ phục vụ trang lịch sử/kỹ năng đã gỡ và các test riêng của chúng |
| dashboard/skills_page.py | Trang Phân tích kỹ năng đã bị gỡ khỏi navigation theo yêu cầu |
| dashboard/skill_intelligence.py | Chỉ phục vụ trang kỹ năng đã gỡ |
| dashboard/market_history.py | Bộ đọc snapshot không còn caller trong sản phẩm |
| processors/market_history.py | Bộ tạo snapshot chỉ phục vụ các tính năng đã gỡ; KPI tuần dùng posted_date trực tiếp |
| config/market_history_iam_policy.json | Policy mẫu cho bộ snapshot đã gỡ; không đổi IAM thật |
| dashboard/activity_store.py | SQLite cũ chỉ còn dùng trong test; sản phẩm dùng S3 |
| dashboard/analytics_ui.py | Gỡ bộ lọc/date picker cũ; chuyển table_page đang dùng về quality_page.py |
| config/skills.json | Dictionary không có caller; normalizer đang dùng logic riêng, giữ nguyên logic này |

Đã xóa các test chỉ kiểm tra chức năng bị gỡ. Các kiểm tra quyền thao tác cá nhân
và moderation trước đây dùng ActivityStore được chuyển sang S3Store/FakeS3.

Module phân tích khoảng lương salary_analytics.py và bốn test riêng đã được xóa
ở lượt trước; không tính lại vào số file/line giảm của lượt này.

## Đã thu gọn

- analytics_sources.py: bỏ signatures, skill_table, public_dataset, event_documents,
  snapshot_documents, source_selector; giữ nguồn đọc cho Data Quality.
- weekly_metrics.py: bỏ percent_delta và snapshot_frames cũ; giữ nguyên
  filter_jobs, period_counts, weekly_comparison và change_label đang dùng.
- run_pipeline.py và export_itviec_parquet.py: bỏ tạo snapshot lịch sử phụ sau publish/export.
  Discovery, checkpoint URL, current/history sự kiện, staging, ETag CAS và journal phục hồi vẫn hoạt động.
- theme.css: bỏ selector riêng cho skills_kpis; giữ responsive của quality_kpis và dashboard.
- Bỏ import không dùng trong monitoring, collector, migration/verifier và cấu hình CloudWatch.
- Bỏ binding user không dùng ở saved_jobs, vẫn gọi require_role trước đọc dữ liệu.
- Bỏ python-dotenv khỏi dependency trực tiếp và lock; không có caller trong source.
  Đã kiểm tra metadata: dependency dotenv của uvicorn chỉ thuộc extra standard không được project yêu cầu.
- Bỏ section analytics dành riêng cho reader snapshot khỏi secrets.toml.example.
  Không chỉnh secrets.toml thật hoặc bản backup credentials.
- Dọn 74 file bytecode trong các thư mục source; không dọn .venv/data hay tiến trình đang chạy.

## Tên test và tài liệu

| Tên cũ | Tên hiện tại |
|---|---|
| tests/test_activity.py | tests/test_job_actions.py |
| tests/test_analytics.py | tests/test_quality_analysis.py |
| tests/ui_analytics_smoke.py | tests/ui_data_quality_smoke.py |

Đã cập nhật CI, README và file-list exporter. Các báo cáo/screenshot theo thời điểm
vẫn được giữ làm tài liệu viết báo cáo; không phải source chạy trong ứng dụng.

## Các phần không nằm trên UI nhưng vẫn cần

- Thu thập, xử lý, staging/publish, worker phục hồi và cấu hình systemd.
- Công cụ backup, cảnh báo và bảo vệ dữ liệu đã chuẩn bị cho đợt deploy sau.
- Bootstrap/reset/audit tài khoản, script kiểm tra/migration moderation và SQL dựng schema.
- Local/S3 moderation là backend/fence/helper còn được factory và DynamoDB Phase 3 sử dụng.
- audit_data_quality.py và data_quality_checks.py vẫn phục vụ lệnh audit thủ công;
  không xóa chỉ vì không nằm trên navigation.
- Preview chỉ đọc và các exporter phục vụ kiểm tra/bàn giao thủ công.
- job_schema.json là hợp đồng tham chiếu dữ liệu; không đổi schema, enum hoặc dữ liệu thật.

## Kết quả kiểm tra

- 145 unit tests PASS; 73,743 giây.
- 7 bộ UI smoke PASS: đăng ký, moderation, dashboard/tiếng Việt, hiệu năng/quyền,
  tài khoản, Data Quality và tuyển dụng.
- Node clock test PASS: ranh giới ngày/đêm và dọn timer.
- AST toàn bộ source Python hợp lệ; không còn import không dùng trong ứng dụng/công cụ
  theo kiểm tra AST; các định nghĩa đơn lẻ được đối chiếu lại thủ công.
- Không có đường dẫn file thiếu trong exporter; không có import/runtime caller trỏ
  tới các module đã xóa.
- Đối chiếu 413 file trong data và .streamlit trước/sau: dữ liệu và cấu hình riêng tư
  giữ nguyên checksum. Chỉ secrets.toml.example thay đổi có chủ đích.
- Giảm số test vì đã bỏ test của chức năng bị xóa; không bỏ kiểm tra chức năng còn hoạt động.

Chi tiết máy đọc: [unused_code_cleanup.json](unused_code_cleanup.json).
Backup source trước sửa và manifest đối chiếu nằm trong thư mục tạm vnjob-unused-cleanup-20261102-214650
ngoài project. Không sao chép nội dung secrets vào backup source.

Chưa nghiệm thu AWS live, chưa deploy EC2. Phân tích tĩnh không chứng minh các script
ngoài project không gọi API nội bộ; các entrypoint vận hành rõ ràng được giữ lại.
