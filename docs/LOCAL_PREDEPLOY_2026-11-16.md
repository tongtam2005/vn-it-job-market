# Hoàn thiện local trước triển khai ngày 16 tháng 11 năm 2026

Chưa triển khai EC2, chưa chạy crawler và không ghi dữ liệu lên AWS trong đợt sửa này.

## Thay đổi

- `dashboard/time_utils.py`: timestamp thu thập không có timezone từ Athena được hiểu là UTC; đổi sang Asia/Ho_Chi_Minh để hiển thị và xác định ngày chốt tuần. Ngày đăng và hạn tuyển vẫn là ngày lịch của nguồn.
- `dashboard/job_data.py`: chuyển first_seen/last_seen sang giờ Việt Nam khi đọc Athena.
- `dashboard/market_dashboard.py`: thời điểm cập nhật dùng toàn dataset thay vì đổi theo bộ lọc; có nhãn giờ Việt Nam. Sáu biểu đồ chia thành hai hàng, mỗi hàng ba biểu đồ.
- `collectors/extract_itviec_job.py`: nhận diện các nhãn nguồn rõ ràng như No requirements/No experience required/Không yêu cầu kinh nghiệm; trả số tháng bằng 0. Không suy đoán từ mô tả chung.
- `processors/clean_itviec.py`: hỗ trợ cùng các nhãn rõ ràng trong experience_raw của bản ghi cũ khi experience_months còn thiếu. Thông tin không xác định vẫn giữ Không xác định.
- `dashboard/quality_page.py`: hiển thị mốc ghi nhận dữ liệu local gần nhất bằng giờ Việt Nam; cảnh báo khi mốc này quá 30 giờ.
- Mock Streamlit trong unit test hỗ trợ dialog; bổ sung kiểm thử UTC, offset hỗn hợp, chuyển ngày lúc nửa đêm Việt Nam và kinh nghiệm.

## Dữ liệu local

Đã tải bản publish `20261116T081103Z-0f1d9356` từ bucket hiện có bằng `utils/sync_local_dataset.py`, gồm current JSON, clean JSON và canonical Parquet. Trước khi thay thế đã kiểm tra run-id, ETag, checksum nếu có và sự thống nhất định danh/số lượng bản ghi giữa các artifact.

Bản cũ được giữ ở `data/backups/local-sync/20261116T093650Z-26d76a38/`, có manifest và SHA256 của bộ tải về.

Sau tải, đã chạy clean và export Parquet ở local để áp dụng nhận diện kinh nghiệm. Giữ nguyên 1.138 bản ghi: 645 ACTIVE, 493 EXPIRED. Có 105 bản ghi chuyển cách hiển thị kinh nghiệm sang Không yêu cầu; không còn kinh nghiệm Không xác định trong bộ dữ liệu này. Còn 469 cấp bậc Không xác định và 893 bản ghi không có lương dạng số; không tự điền thông tin thiếu.

Không phát hiện trùng job_id/URL, thiếu định danh/tiêu đề/công ty/địa điểm/kỹ năng hoặc khoảng lương đảo ngược theo bộ kiểm tra hiện hành. Mốc ghi nhận gần nhất là 16/11/2026 15:43:51 +07:00.

Local clean/Parquet sau chuẩn hóa có thể khác AWS ở trường kinh nghiệm. AWS chưa áp dụng thay đổi; lần pipeline chạy trên source mới sau triển khai mới sử dụng quy tắc mới.

## Đồng bộ thủ công về local

Không chạy pipeline local đồng thời khi đồng bộ. Từ thư mục project:

```powershell
.\.venv\Scripts\python.exe utils/sync_local_dataset.py
```

Công cụ chỉ đọc AWS và thay ba file dữ liệu trên máy sau sao lưu. Không tải dữ liệu tài khoản, không đổi cấu hình AWS và không tạo đồng bộ tự động. Sau tải có thể chạy clean/export ở local nếu muốn áp dụng quy tắc source local mới hơn.

## Kiểm thử

- 144 unit tests PASS, gồm 4 test mới về thời gian/kinh nghiệm.
- 6 bộ UI offline PASS: đăng ký, moderation, giao diện tiếng Việt, hiệu năng/an toàn, tài khoản và chất lượng dữ liệu.
- Kiểm thử đồng hồ Việt Nam và chuyển ngày/đêm PASS.

Đây là xác nhận local; không phải kết quả triển khai hoặc kiểm thử tải production.
