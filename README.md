# Vietnam IT Job Market

Nền tảng thu thập, xử lý và phân tích dữ liệu tuyển dụng CNTT từ ITviec. Giao diện Streamlit có tổng quan công khai, đăng ký/đăng nhập bằng email, vai trò USER/ADMIN, lưu việc làm, lịch sử ứng tuyển, hồ sơ và quản trị moderation.

## Cấu trúc

```text
collectors/    Discovery và thu thập theo batch
processors/   Đồng bộ current, làm sạch, xuất Parquet
dashboard/    Streamlit, authentication, nghiệp vụ và storage
  pages/system_status.py  Trang trạng thái hệ thống
config/       Hợp đồng dữ liệu, dictionary và mẫu IAM
sql/          DDL/views, kiểm tra và migration moderation
tests/        Unit tests, UI smoke và benchmark offline
docs/         Hướng dẫn kiến trúc, vận hành và kết quả kiểm thử
  archive/source_snapshots/  Source lịch sử, giữ nguyên nội dung
deploy/ec2/   Script và cấu hình triển khai (chỉ chạy khi chủ động deploy)
utils/        Công cụ xuất source phục vụ bàn giao
data/         Dữ liệu/runtime local; không xóa khi dọn source
```

Tên file Python dùng lowercase_snake_case. Các module domain hiện có được giữ; không chia package hàng loạt. Trang System Status dùng `st.Page` với URL `System_Status` để giữ đường dẫn trước khi đổi tên file.

## Chạy local

Từ thư mục project trên Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```

Nếu chưa có môi trường, tạo bằng `python -m venv .venv`. Dùng `.streamlit/secrets.toml.example` làm mẫu cấu hình, không đưa secrets thật vào Git/source package. Ứng dụng bình thường đọc AWS thật theo cấu hình và credential chain của SDK; kiểm thử offline bên dưới dùng fake clients. Không dùng cấu hình mẫu để thay thế hoặc khởi tạo đè dữ liệu đang có.

## Kiểm thử local

```powershell
$env:AWS_EC2_METADATA_DISABLED = 'true'
$env:PYTHONDONTWRITEBYTECODE = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_*.py'
.\.venv\Scripts\python.exe tests/ui_registration_smoke.py
.\.venv\Scripts\python.exe tests/ui_moderation_smoke.py
.\.venv\Scripts\python.exe tests/ui_vietnamese_smoke.py
.\.venv\Scripts\python.exe tests/ui_performance_safety.py
```

Các script `dashboard/verify_*`, `deploy_moderation_*`, `deploy/ec2/provision.py` và `remote.py` có thể truy cập hoặc thay đổi AWS. Chúng không thuộc bộ kiểm thử offline; không chạy tự động trong cleanup.

Bổ sung kiểm thử giao diện tài khoản và chất lượng dữ liệu (trong cùng môi trường Python):

```powershell
python tests/ui_account_improvements.py
python tests/ui_data_quality_smoke.py
```

## Tài liệu

- [Dọn code không còn sử dụng](docs/UNUSED_CODE_CLEANUP.md) — trạng thái source hiện hành và kiểm thử sau cleanup.

- [Hoàn thiện các tiêu chí thu thập, tuyển dụng và phục hồi](docs/CRITERIA_COMPLETION.md) — thay đổi local 02/11/2026 và điều kiện kích hoạt EC2.
- [Runbook xử lý sự cố và backup](docs/OPERATIONS_RUNBOOK.md).

- [Báo cáo xây dựng analytics](docs/ANALYTICS_COMPLETION.md) — tài liệu theo thời điểm; hiện chỉ giữ trang Chất lượng dữ liệu, hai trang lịch sử và kỹ năng đã gỡ cả source.
- [Thu gọn nội dung UI bị lặp](docs/UI_DEDUPLICATION.md) — bố cục hiện tại và các bảng chuyển sang xem theo yêu cầu.

- [Cải tiến local 01/11/2026 và phần chưa kích hoạt](docs/IMPROVEMENTS_LOCAL.md) — trạng thái mới nhất của source, không phải xác nhận AWS live.

- [Authentication và dữ liệu người dùng](AUTHENTICATION.md)
- [Moderation Phase 3](docs/SOFT_DELETE_PHASE3.md) — Phase 1/2 vẫn được giữ để giải thích compatibility/migration.
- [Tối ưu hiệu năng và giới hạn số đo](docs/PERFORMANCE_LOCAL.md)
- [Giao diện tiếng Việt](docs/UI_VIETNAMESE.md)
- [Triển khai EC2](docs/EC2_DEPLOYMENT.md) và [truy cập công khai](docs/EC2_PUBLIC_ACCESS.md) — ghi nhận theo thời điểm, không xác nhận trạng thái server hiện tại.
- [Snapshot source lịch sử](docs/archive/source_snapshots/README.md)
- [Phân tích cleanup trước](CLEANUP_ANALYSIS.md) và [kế hoạch/kết quả chuẩn hóa](CLEANUP_REFACTOR_PLAN.md).

## Xuất source local

```powershell
.\.venv\Scripts\python.exe utils/export_ec2_source.py
.\.venv\Scripts\python.exe utils/export_soft_delete_source.py
```

Output mới nằm trong `data/releases/` (đã ignore), không ghi đè snapshot lịch sử trong docs. Đây là thao tác tạo file local, không upload/deploy. EC2 exporter xuất source và tests; Phase 3 exporter xuất snapshot hiện tại kèm full code, bao gồm các module/script cần để bộ test hoạt động. Cả hai loại trừ `.venv`, runtime data và secrets thật. `deploy/ec2/build_release.py` vẫn tạo tar triển khai local ở `data/releases/ec2-source.tar.gz`.

## Dữ liệu và vận hành

Giữ nguyên `data/raw`, `current`, `history`, `clean`, `analytics` và marker/state trong `data/control`. Các file chỉ được phân loại là artifact test khi đã có bằng chứng; không xóa JSON/Parquet theo đuôi file. Không đổi tên S3 key, bảng DynamoDB/Athena, enum hay systemd service khi chuẩn hóa source.

Thay đổi local không tự đồng bộ lên EC2. Chỉ triển khai khi có yêu cầu rõ ràng **“Đẩy lên EC2”**.
