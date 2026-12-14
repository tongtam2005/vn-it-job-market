# Vietnam IT Job Market

Nền tảng thu thập, xử lý và phân tích dữ liệu tuyển dụng CNTT Việt Nam từ ITviec, hiển thị qua giao diện Streamlit tích hợp xác thực người dùng (`USER` / `ADMIN`), lưu việc làm, lịch sử ứng tuyển, kiểm duyệt tin tuyển dụng (soft-delete trên DynamoDB/S3/Athena) và giám sát chất lượng dữ liệu.

## Cấu trúc dự án

```text
vn-it-job-market-demo/
├── .streamlit/          # Cấu hình giao diện và mẫu biến bí mật Streamlit
├── collectors/          # Thu thập danh sách URL và trích xuất chi tiết việc làm theo batch
├── processors/          # Đồng bộ trạng thái hiện hành, làm sạch dữ liệu và xuất Parquet
├── dashboard/           # Ứng dụng web Streamlit (entrypoint: dashboard/app_streamlit_entrypoint.py)
│   ├── auth/            # Đăng nhập, bảo mật tài khoản, mật khẩu, đăng ký
│   ├── storage/         # Lưu trữ S3 người dùng, codec DynamoDB
│   ├── core/            # Client AWS, cache theo lượt render, chuyển giờ Việt Nam
│   ├── datasource/      # Đọc dữ liệu Athena, JSON local, trạng thái hệ thống
│   ├── analytics/       # Tính KPI tuần, kiểm tra chất lượng dữ liệu
│   ├── services/        # Thao tác cá nhân: lưu việc, ứng tuyển, hồ sơ
│   ├── moderation/      # Kiểm duyệt (xóa mềm/khôi phục) trên DynamoDB/S3/local
│   ├── ui/              # Thành phần giao diện, nhãn tiếng Việt, theme (ui/assets/*.css)
│   └── pages/           # Các trang Streamlit (page_*.py)
├── config/              # Schema dữ liệu chuẩn và chính sách IAM mẫu
├── sql/                 # DDL bảng và view Amazon Athena
├── data/                # Dữ liệu local (raw, current, history, clean, analytics, quality_review, control)
├── requirements.txt     # Danh sách thư viện Python của dự án
└── README.md            # Tài liệu gốc của dự án
```

## Cài đặt & Khởi chạy

Chạy từ thư mục gốc của dự án trên Windows PowerShell:

```powershell
# 1. Cài đặt thư viện (sử dụng môi trường ảo .venv)
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. Cấu hình thông tin kết nối AWS / Streamlit (nếu chạy môi trường mới)
# Sao chép .streamlit/secrets.toml.example thành .streamlit/secrets.toml và điền thông số phù hợp

# 3. Khởi chạy ứng dụng chính
.\.venv\Scripts\python.exe -m streamlit run dashboard/app_streamlit_entrypoint.py
```

## Luồng xử lý dữ liệu (ETL Pipeline)

1. **Khám phá & Thu thập (`collectors/`)**:
   - `discover_itviec_jobs.py`: Quét danh mục tuyển dụng và lưu danh sách URL.
   - `itviec_batch_collector.py`: Thu thập chi tiết từng batch việc làm thông qua `itviec_collector.py` và `extract_itviec_job.py`.
2. **Đồng bộ & Làm sạch (`processors/`)**:
   - `sync_itviec_current.py`: Hợp nhất dữ liệu vào `data/current/itviec/current_jobs.json` và ghi lịch sử biến động.
   - `clean_itviec.py`: Chuẩn hóa địa điểm, kỹ năng, mức lương, cấp bậc ra `data/clean/itviec/current_jobs_clean.json`.
   - `export_itviec_parquet.py`: Xuất tệp phân tích `data/analytics/itviec/current_jobs.parquet` phục vụ truy vấn Athena.
3. **Điều phối & Cập nhật theo yêu cầu Quản trị viên (`processors/run_pipeline.py`)**:
   - `run_pipeline.py` & `pipeline_state.py`: Điều phối trọn gói chu trình thu thập – đồng bộ – làm sạch – xuất Parquet và đẩy lên Amazon S3 / Athena khi Quản trị viên kích hoạt trên trang **Trạng thái hệ thống**.
