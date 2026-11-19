# Hoàn thiện analytics local — 01/11/2026

> Cập nhật cleanup 02/11/2026: đã xóa cả source/helper chỉ phục vụ “Xu hướng lịch sử” và “Phân tích kỹ năng”, cùng bộ tạo/đọc snapshot không còn caller. Data Quality và biểu đồ kỹ năng trong Tổng quan vẫn hoạt động. ADMIN hiện có 10 trang; Cổng tuyển dụng đã được gỡ cả source. Các mục bên dưới là báo cáo lịch sử, không phải danh sách source/chức năng hiện hành. Xem [UNUSED_CODE_CLEANUP.md](UNUSED_CODE_CLEANUP.md) và README để chạy test hiện tại.

## Phạm vi và file

Chỉ sửa/test local; không gọi AWS API thật, deploy, restart dịch vụ, sửa IAM/Nginx/HTTPS, upload source hoặc chạy lại pipeline.

File source mới:

- `dashboard/analytics_sources.py`: đọc JSON theo file signature, cache và quality reader Athena.
- `dashboard/analytics_ui.py`: bộ lọc pandas, khoảng ngày và phân trang 50 dòng.
- `dashboard/quality_analysis.py`, `quality_page.py`: diagnostics/score/review và UI ADMIN.
- `dashboard/historical_analysis.py`, `historical_page.py`: ngữ nghĩa lịch sử và UI public.
- `dashboard/skill_intelligence.py`, `skills_page.py`: rule nghề, top skill, cặp kỹ năng, skill gap và UI public.

File đã sửa: `dashboard/app.py`, `dashboard/admin_monitoring.py`, `dashboard/assets/theme.css`, `tests/ui_vietnamese_smoke.py`, `tests/benchmark_pages.py`, `.github/workflows/offline-tests.yml`, `README.md`.

Tests mới: `tests/test_analytics.py`, `tests/test_analytics_sources.py`, `tests/ui_analytics_smoke.py`.

Report mới dưới `docs/analytics_completion/`: quality/historical/skill summaries, `level_review.csv`, checksum trước/sau, tests, benchmark và ảnh preview. Không ghi report vào data/current/history/clean/analytics.

## Data Quality

Giữ entrypoint và URL `data-quality`; ADMIN guard chạy trước mọi đọc file/cache/Athena. Có chọn clean JSON local hoặc dataset nguồn Athena mọi trạng thái. Reader mới dùng schema hiện có, một query cache 300 giây, serialize skills bằng CAST AS JSON theo [tài liệu Athena](https://docs.aws.amazon.com/athena/latest/ug/converting-native-data-types-to-json.html). SQL này được kiểm thử giả lập, chưa chạy AWS live trong task.

KPI/bảng gồm tổng jobs, duplicate job_id/URL, thiếu ID/title/company/location/skills, không có salary số, level/experience chưa xác định, salary đảo ngược/âm/không hợp lệ, status ngoài ACTIVE/EXPIRED và location bất thường. Trường nguồn hoàn toàn không có hiển thị N/A/“Thiếu trường nguồn”, không giả 0. Location chỉ phát hiện rỗng/unknown/URL/HTML/xuống dòng; không coi thành phố mới hoặc nhiều địa điểm là lỗi.

Chi tiết chia radio, chỉ tạo bảng nhánh đang xem; phân trang 50 dòng. Duplicate KPI tính bản ghi dư, bảng chi tiết giữ tất cả bản ghi liên quan. Không có nút tự sửa/xóa/overwrite.

### Điểm chất lượng nội bộ

`Score = 100 × (1 − Σ(wᵢ × issue_countᵢ / N) / Σ(wᵢ khả dụng))`.

N=0 thì không có điểm. Bỏ qua quy tắc thiếu trường nguồn, hiển thị số quy tắc và trọng số khả dụng. Giao diện ghi “Điểm chất lượng dữ liệu là chỉ số nội bộ của hệ thống.” Đây không phải chuẩn chính thức và không đo độ đại diện hoặc xác nhận mọi nội dung đều đúng.

| Quy tắc | Trọng số |
|---|---:|
| Trùng job_id | 15 |
| Trùng URL | 5 |
| Thiếu job_id | 10 |
| Thiếu title | 15 |
| Thiếu company | 10 |
| Thiếu location | 5 |
| Thiếu skills | 10 |
| Không có salary dạng số | 3 |
| Level chưa xác định | 4 |
| Experience chưa xác định | 3 |
| Salary bất thường | 15 |
| Status bất thường | 5 |

Lương/cấp bậc thiếu có trọng số thấp vì có thể do nguồn không cung cấp, không tự đồng nghĩa dữ liệu sai.

Kết quả clean local: 893 jobs, điểm 95.8/100, 359 level chưa xác định, 79 experience chưa xác định, 703 tin không có salary số. Các mục trùng ID/URL, thiếu trường định danh/skills và salary/location/status bất thường bằng 0 theo bộ quy tắc hiện tại. Không gọi đây là chứng nhận dataset hoàn hảo.

### Review level

Đọc raw local theo job_id khi có để lấy level_raw; gọi lại đúng normalize_level hiện tại, không sao chép hoặc thay rule. Bảng có title, company, level_raw, level hiện tại, đề xuất, level trong report cũ, nguồn đối chiếu và trạng thái chưa có xác nhận review.

Kết hợp ứng viên khác rule hiện tại với danh sách report trước. Report cũ có 39 ứng viên; giá trị hiện tại có thể đã trùng đề xuất sau đợt xử lý trước, nên không khẳng định 39 dòng vẫn là 39 lỗi. Không tự xác nhận review hoặc sửa case nào. Thiếu raw/report thì ghi giới hạn, không tạo dữ liệu nguồn giả.

## Historical Analytics

Public `historical-analytics`, ba nhánh lazy:

1. **Theo ngày đăng:** dùng dataset/skills cached của dashboard hoặc clean JSON local, luôn lọc moderation. Có company/location/level/skill/date filters. Group ngày/tuần/tháng, tuần bắt đầu thứ Hai. Chart tổng theo ngày đăng và top 5 skill/company/location theo kỳ đăng. Không gọi là active lịch sử; không phục dựng tin đã biến mất khỏi current.
2. **Sự kiện thu thập:** đọc `data/history/itviec/events_*.json` theo signature. NEW là lúc hệ thống phát hiện, UPDATED là sự kiện cập nhật, không phải ngày đăng. Deduplicate event giống nhau, giữ các lần cập nhật khác thời điểm của cùng job. Company/date filter; group ngày/tuần/tháng. Bảng chỉ tạo khi chọn xem.
3. **Snapshot hoạt động:** đọc `data/control/market_history`, chỉ snapshot schema hợp lệ có job_id/status, đếm ACTIVE theo ngày, giữ capture cuối ngày và áp dụng danh sách gỡ hiện tại. Cần ít nhất hai ngày; không nội suy ngày trống hoặc suy ngược từ posted_date. Snapshot current không chứng minh discovery bao phủ toàn nguồn.

Timestamp theo Asia/Ho_Chi_Minh; file/event lỗi bị đếm và bỏ qua thay vì tạo dữ liệu thay thế. Lịch sử local thuộc máy đang chạy, không tự bằng lịch sử EC2/S3. Không tự scan S3 archives hay thêm schema.

Dữ liệu thực hiện có: 187 file, 893 NEW, 71 UPDATED, 60 ngày đăng có tin, một ngày snapshot. Đủ cho chart ngày/tuần/tháng theo ngày đăng, top skill/company/location theo kỳ đăng và NEW/UPDATED theo thời gian quan sát.

Chưa đủ: active theo snapshot, skill snapshot trend và EXPIRED chính xác. Hiển thị empty state, không chart giả. EXPIRED chỉ nhận từ event thật trong file có `summary.snapshot_complete is True`; không expire vì vắng mặt trong discovery. Không thay logic sync/pipeline.

## Skill Intelligence

Public `skill-intelligence`, dùng dataset/skills cached hoặc clean JSON, cùng moderation. Không đọc accounts/activity. Bộ lọc thực hiện trên pandas.

### Mapping nghề

Rule rõ ràng từ title hoặc tập skills, đa nhãn, không AI inference. Title được bỏ dấu để hỗ trợ “an ninh/bảo mật”. Nếu title chưa khớp, xét kỹ năng:

| Nhóm | Ví dụ dấu hiệu | Ngưỡng kỹ năng |
|---|---|---:|
| Backend | backend/server side; Spring/Django/FastAPI/ASP.NET/Laravel/Node.js… | 1 |
| Frontend | frontend/UI; React/Angular/Vue/Next.js… | 1 |
| Data | Data Engineer/Analyst/Scientist/Architect, BI; Spark/ETL/Airflow/Power BI/Tableau/dbt… | 2 |
| AI / ML | AI/ML/machine learning/NLP; TensorFlow/PyTorch/LLM… | 2 |
| DevOps / Cloud | DevOps/SRE/cloud engineer; Kubernetes/Terraform/Ansible/Jenkins/CI/CD/Docker | 2 |
| Mobile | Mobile/iOS/Android; Flutter/Kotlin/Swift/React Native… | 1 |
| QA / Testing | QA/QC/Tester/SDET; Selenium/Cypress/Playwright/Appium… | 1 |
| Security | Security/Pentest/an ninh/bảo mật; SIEM/OWASP/Burp Suite… | 1 |
| Khác | Không đủ dấu hiệu | — |

Python/SQL đơn lẻ không đủ gán Data/AI. Một Fullstack có thể thuộc nhiều nhóm; tổng nhóm có thể vượt tổng jobs. Có bảng giải thích dấu hiệu. Không ghi mapping vào backend hoặc thay level/enum.

Mapping local: Backend 140, Frontend 81, Data 51, AI/ML 110, DevOps/Cloud 89, Mobile 44, QA/Testing 85, Security 50, Khác 333. Số được tính động, không hardcode vào UI; report local này chưa kiểm chứng moderation AWS thực tế.

### Top skills, co-occurrence và gap

- Kỹ năng so sánh bằng NFKC/strip/casefold, không tự dịch hoặc thêm skill. Một job-skill chỉ đếm một lần. Tỷ lệ = job yêu cầu skill / tổng job duy nhất của nhóm ×100, gồm cả job thiếu skills trong mẫu số. Tổng tỷ lệ có thể vượt 100%. Có company/location/level distribution, level giữ tiếng Anh.
- Co-occurrence lấy tập skills duy nhất mỗi job, tạo cặp không thứ tự rồi đếm số job có cả hai. Heatmap/bảng giới hạn 12 skill phổ biến, có ngưỡng hỗ trợ tối thiểu; ô dưới ngưỡng và đường chéo để trống, không giả số 0. Không gọi đây là correlation/nhân quả.
- Skill Gap so skills đã chọn/nhập với top 10 skill thực của nhóm nghề, hiển thị đã có và có thể bổ sung kèm tần suất. Không lưu vào profile/S3/cache dùng chung. Disclaimer: “Gợi ý dựa trên dữ liệu tuyển dụng hiện có và chỉ mang tính tham khảo.” Không đánh giá năng lực chính thức.
- Skill snapshot trend cần >=2 ngày có skills, dùng hai snapshot mới nhất, cùng filter/nghề/moderation hiện tại. Đếm tăng/giảm/ổn định theo số job; cỡ mẫu khác có thể ảnh hưởng kết quả. Một snapshot hiện tại → empty state đúng yêu cầu.

## Navigation, hiệu năng và kiểm thử

Navigation: PHÂN TÍCH gồm Tổng quan/Lịch sử/Kỹ năng; giữ TÀI KHOẢN và QUẢN TRỊ cùng toàn bộ URL cũ, gồm System_Status. Có 12 trang với ADMIN. Role check phía server giữ nguyên.

146 unit tests và 6 UI suites PASS: registration/auth, moderation/delete/restore/audit, Vietnamese/navigation, performance safety, account improvements, analytics mới. Không xóa test; cập nhật expected navigation. Tests mới bao phủ duplicate, missing/N/A, score, salary, review read-only, group thời gian/ngữ nghĩa posted_date, events/expired, mapping, denominator, co-occurrence, gap, cache signature/query count và ADMIN guard trước đọc dữ liệu.

Benchmark offline 10 trang × cold/warm với fake SDK 10ms/call: 14 mẫu của 7 trang cũ có call dictionaries khớp trước cải tiến. Lịch sử/kỹ năng cold mỗi trang 2 Athena queries, warm 0; quality AWS cold 1, warm 0. Không query theo card/job/filter. Cache 300 giây, lịch sử và raw chỉ đọc khi nhánh cần. Không cam kết latency AWS thực tế.

Visual QA: preview loopback dùng dataset local thật, SDK bị chặn. Đã xem quality/review 39 dòng, ngày đăng, NEW/UPDATED, empty snapshot và top skill/co-occurrence; đo không tràn ngang toàn trang ở desktop 1920, laptop 1366 và mobile 390px trên các trạng thái kiểm tra. Dataframe vẫn cuộn nội bộ. ADMIN preview là fixture trong script tạm, không thêm bypass vào app. Chưa xác nhận IAM/SQL AWS live hoặc tải production. Với nhiều snapshot/dataset lớn cần phân vùng và query lịch sử thay vì nạp tất cả khi mở nhánh.

## Bảo toàn dữ liệu và giới hạn

Checksum của 190 file trước/sau khớp: current JSON, clean JSON, Parquet và 187 history. Không file mất hoặc thêm history trong lượt kiểm tra; xem `analytics_completion/data_integrity.json`. Review chỉ ghi dưới docs, không sửa 39 case.

Không đổi authentication, schema/key S3/Athena/Glue/DynamoDB, moderation transaction hoặc pipeline. Không deploy EC2, restart dịch vụ, sửa Nginx/HTTPS hoặc upload source.

Giới hạn: nguồn ITviec chưa đại diện toàn thị trường; mapping heuristic chưa có accuracy từ nhãn chuyên gia; local history không tự bằng AWS; chưa có hai snapshot/expired đủ căn cứ; score phụ thuộc rule và không đo mọi lỗi nội dung; location chỉ phát hiện dấu hiệu rõ; chưa load-test đồng thời/RAM EC2.

ĐÃ BỔ SUNG DATA QUALITY, HISTORICAL ANALYTICS VÀ SKILL INTELLIGENCE TRÊN LOCAL. KHÔNG TỰ SỬA DỮ LIỆU THẬT, KHÔNG THAY ĐỔI BACKEND NGOÀI PHẠM VI CẦN THIẾT VÀ CHƯA DEPLOY EC2.
