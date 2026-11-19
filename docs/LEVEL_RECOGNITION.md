# Nhận diện cấp bậc công việc — bản local

Ngày 31/10/2026. Thực hiện theo yêu cầu bổ sung nhận diện sau đợt giữ giá trị level tiếng Anh. Chưa deploy EC2, không gọi AWS, không chạy lại clean/export/publish trên dữ liệu thật.

## Quy tắc mới

- Tách `Director` khỏi `Head`, `Architect` khỏi `Principal` để không gộp sai hai cấp bậc này.
- Nhận diện từ `Executive` và `Head` đứng riêng, giữ các alias đã có như CTO, Sr, Jr, Mid, trainee.
- Xử lý dấu ngoặc vuông, dấu hai chấm, dấu gạch ngang Unicode và các dấu phân cách tương tự; chỉ khớp từ độc lập, không bắt `directory` thành Director hoặc `headless` thành Head.
- Ưu tiên thông tin trong title như trước. Chỉ khi title chưa xác định mới đọc `level_raw` nếu nguồn có cung cấp chuỗi rõ ràng.
- Giữ thứ tự ưu tiên khi nhiều từ cùng xuất hiện: Executive → Director → Head → Manager → Principal → Architect → Expert → Lead → Senior → Middle → Junior → Fresher → Intern → All levels. Ví dụ Principal Architect vẫn là Principal, Chief Architect vẫn là Executive.
- Không suy đoán level từ số năm kinh nghiệm, mô tả dài hoặc tên công nghệ. Không nhận diện được thì giữ “Không xác định”; không tự gán Junior/Senior cho mọi tin.

Các giá trị chuẩn vẫn là tiếng Anh. UI dùng option lấy từ dữ liệu thay vì danh sách cố định nên Architect/Director xuất hiện tự động khi dữ liệu mới có các giá trị này. Nhãn “Cấp bậc” và giao diện chung vẫn tiếng Việt.

`level_raw` hiện có thể rỗng do collector chưa trích xuất; fallback chỉ hữu ích nếu nguồn thực sự cung cấp trường đó. Không thay collector để bịa thông tin còn thiếu. `Staff` hoặc thuật ngữ ngoài bộ quy tắc hiện tại vẫn cần đánh giá trước khi bổ sung.

## Phạm vi code

- processors/clean_itviec.py: normalize_level nhận thêm level_raw tùy chọn; clean_job truyền trường nguồn này. Không thêm/bỏ JSON key, không thay schema, ID, hash, moderation hoặc dữ liệu người dùng.
- tests/test_level_normalization.py: 6 test về 14 cấp bậc, ưu tiên, dấu phân cách/alias, raw fallback, tránh đoán sai và clean_job không sửa input.
- dashboard không cần thêm enum hoặc selectbox mới: filter/chart/table tiếp tục dùng giá trị level từ dữ liệu.

## Dry run dữ liệu local

Đọc một snapshot current gồm **892 tin**, so sánh quy tắc cũ/mới trong bộ nhớ:

| Thay đổi | Số tin |
|---|---:|
| Principal → Architect | 36 |
| Head → Director | 2 |
| Không xác định → Middle | 1 |

Số tin “Không xác định”: **360 → 359**. Không tuyên bố giảm mạnh số thiếu thông tin: các tin còn lại chưa khớp title/level_raw với bộ quy tắc. Đây là số ở snapshot local, không phải số liệu production.

Không chạy main() của processor; không ghi current/clean/Parquet, S3, Athena hoặc DynamoDB. Do đó dữ liệu cũ và dashboard đang chạy trên EC2 chưa tự thay đổi. Quy tắc mới áp dụng khi pipeline dùng bản code mới để xử lý dữ liệu; việc cập nhật/publish dữ liệu thật là bước riêng cần yêu cầu rõ ràng.

## Kiểm tra

Toàn bộ **102 unit tests PASS** (43,180 giây), gồm 6 test nhận diện mới. UI smoke PASS, xác nhận bộ lọc, biểu đồ, bảng và chi tiết vẫn giữ các giá trị tiếng Anh; các luồng USER/ADMIN và navigation vẫn hoạt động. Syntax check PASS. So sánh clean_job cũ/mới trên 892 tin trong bộ nhớ cho thấy tập key và mọi giá trị ngoài level giữ nguyên; không có thay đổi schema hoặc ghi dữ liệu.
