# Sắp xếp lại giao diện BI — local

Ngày 31/10/2026. Giữ phong cách xanh trắng và chức năng hiện tại, không làm lại ứng dụng.

## Vấn đề quan sát trước khi sửa

Kiểm tra thực tế bằng trình duyệt local cho thấy vùng Guest/Login nằm giữa header và page title, có chiều rộng giới hạn và khoảng trống lớn. Năm KPI dùng delta chữ khiến Streamlit vẽ mũi tên tăng dù không có dữ liệu so sánh. Grid ba cột cố định của từng hàng chưa phù hợp laptop; legend và tỷ lệ nhỏ của donut địa điểm chật. Nhãn doanh nghiệp dài gây thiếu không gian. Biểu đồ lương và bảng đặt cạnh nhau làm bảng quá hẹp; chi tiết việc làm đang chọn xuất hiện trước analytics. Một số kiểu chữ và input cần điều chỉnh độ tương phản.

## Layout hiện tại

```text
Header xanh
Guest status nhỏ + Đăng nhập (mặc định chưa có form)
Page title + mô tả + metadata thật
5 KPI không có delta giả
6 chart theo grid responsive
Phân tích công khai lương — toàn chiều rộng
Bảng việc làm — toàn chiều rộng
Chọn / xem chi tiết / Save / Apply
Footer nhẹ

Sidebar 280 px khi mở trên desktop/laptop:
navigation theo quyền → account area nếu đã login → các filter của trang
```

- 1920×1080: KPI một hàng 5 card; analytics 3 cột × 2 hàng.
- 1366×768: KPI 3+2; analytics 2 cột × 3 hàng.
- Breakpoint nhỏ hơn có 2/1 cột KPI và 1 cột chart. Hai kích thước nêu trên đã được kiểm tra trực quan và đo DOM; chưa chứng nhận mọi điện thoại/trình duyệt khác.
- Mỗi chart nhỏ cao 350 px, card cùng hàng cao 460 px ở hai kích thước đã kiểm tra. KPI cao 110 px, số KPI khoảng 27–28 px. Không dùng height cố định cho toàn trang hoặc position:absolute.

## Những khu vực đã chỉnh

### Authentication

Guest mặc định chỉ có dòng trạng thái nhỏ và nút Đăng nhập. Form không render trước khi mở, tránh khu login lớn ở giữa dashboard. Khi mở, form trong card giữa; vẫn có Đăng ký và Quay lại đăng nhập. Có nút Đóng biểu mẫu; pending action không bị xóa khi đóng. Một thao tác Save/Apply mới mở lại authentication nếu cần.

Chỉ sửa phần trình bày và flag hiển thị. Hàm login, configured_users, current_user, require_role, logout và các hàm backend khác trong auth.py giữ nguyên AST so với trước task. Không đổi xác thực, throttling, đăng ký, PBKDF2, account state, USER/ADMIN hoặc quyền server-side.

### Filter

Giữ đủ từ khóa, địa điểm, cấp bậc, kinh nghiệm, công ty và chỉ tin có mức lương. Nhãn/placeholder thống nhất tiếng Việt. Nút Xóa bộ lọc có ở sidebar và empty state, chỉ reset state của 6 bộ lọc. Nút Đồng bộ dữ liệu mới được đổi thành Làm mới dữ liệu vì chỉ clear hai cache load_jobs/load_skills rồi rerun, không phải thao tác ghi AWS hay đồng bộ pipeline.

Empty state có thông báo gọn và reset. Nếu đang có việc làm được chọn, chi tiết vẫn được kiểm tra moderation như cũ; không dùng reset filter để xóa pending action hoặc dữ liệu cá nhân.

### KPI, chart và table

- Giữ nguyên 5 phép tính KPI, bỏ toàn bộ delta chữ/mũi tên không có comparison.
- Một grid 6 phần tử giúp responsive 3/2/1 cột không tạo hàng 2+1 lặp lại. Khoảng cách 16 px; header card có vùng cao đồng nhất để tiêu đề xuống dòng không làm lệch plot.
- Xu hướng dùng đường thẳng nối số liệu thật, bỏ spline smoothing. Giới hạn tick; không thay series/groupby theo ngày.
- Top Skills vẫn horizontal bar và thứ tự lớn nhất phía trên. Các bar theo bảng màu xanh chung.
- Địa điểm chuyển donut sang horizontal bar, giữ đúng aggregation Top 5 + Khác đã có. Không tách/gộp lại location trong dữ liệu nguồn.
- Top doanh nghiệp wrap tick text thành tối đa các dòng cần thiết theo chiều rộng; giữ nguyên category và hover value, không cắt hay sửa tên nguồn.
- Level tiếp tục hiển thị giá trị tiếng Anh. Không khôi phục LEVEL_LABELS.
- Mức độ công khai lương đổi thành bar hai nhóm từ salary_jobs_count và total_jobs. Đây là coverage, không bịa phân bố mức tiền lương.
- Bảng việc làm tách hàng riêng, đủ các cột cũ; chi tiết/picker và Save/Apply nằm sau analytics. Bảng native có thể cuộn bên trong để giữ cột, không tạo tràn ngang toàn trang.

### Các trang USER/ADMIN

Saved Jobs, Applications và Profile giữ card/form hiện có, dùng typography, input, button và màu chung. Các trang System Status, Crawl Status, Data Quality, User Management và Job Management dùng cùng CSS toàn app; không thêm query để trang trí.

Job Management vẫn dùng radio ngang như tab chọn section để **chỉ chạy nhánh đang xem**. Không đổi thành st.tabs eager làm tải audit sớm. Placeholder filter quản trị được Việt hóa. Xóa/khôi phục giữ dialog xác nhận và role guard; không sửa audit transaction hoặc pagination.

## File đã sửa

| File | Thay đổi |
|---|---|
| dashboard/auth.py | Guest compact, mở/đóng form, giữ authentication core |
| dashboard/job_components.py | Chỉ clear flag đóng form khi tạo pending action mới |
| dashboard/market_dashboard.py | Filter/reset, KPI, grid, chart presentation, table/detail placement |
| dashboard/design_system.py | Font/tick, wrap_chart_labels; CSS cache theo mtime để nhận bản CSS mới |
| dashboard/assets/theme.css | Tokens/spacing/type/contrast/input border; grid responsive có scope theo key |
| dashboard/job_management.py | Placeholder tiếng Việt cho filter |
| dashboard/verify_deployment.py | Checker mở Login trước khi kiểm tra nút Đăng ký; **không chạy checker AWS trong task** |
| tests/ui_registration_smoke.py | Kiểm tra Guest form đóng mặc định, mở Login, Logout và flow đăng ký cũ |
| tests/ui_vietnamese_smoke.py | KPI không delta; filter→empty→reset; đóng/mở Login/pending; USER forms; ADMIN tạo USER |
| tests/ui_moderation_smoke.py | Assert audit không đọc ở tab mặc định, chỉ đọc khi chọn Nhật ký |
| docs/UI_VIETNAMESE.md | Cập nhật vị trí auth/luồng compact |

Không thêm module UI mới; helper reset_market_filters và wrap_chart_labels nằm trong module hiện có. Chỉ thêm báo cáo và bằng chứng dưới docs/ui_layout/. Không sửa deploy infrastructure, cấu hình AWS, SQL/schema, normalizer hoặc dữ liệu.

## Native Streamlit và CSS

Menu, form, button, selectbox/multiselect, toggle, metric, dataframe, dialog và section selector vẫn native. Plotly giữ container width, không fixed width. CSS dùng key của container do app sở hữu và data-testid ngắn đã quan sát; không dùng nth-child, class hash hoặc chuỗi DOM sâu. Sidebar collapse và toolbar native được giữ.

Nguồn màu vẫn là design_system.py/theme.css: #3979F9, #729FFA, #B0C9FD, #95C3D3, #FFFFFF, #F6F8FC, #1F2937, #64748B; border #E5E7EB/#CBD5E1. Metadata đo trên trình duyệt là rgb(100,116,139), 12 px, không opacity thấp. Không tải font ngoài.

## Kiểm thử và hiệu năng

Kết quả cuối: **102 unit tests PASS** (45,708 giây), **4 UI smoke scripts PASS**, syntax check PASS. Bộ UI smoke kiểm tra GUEST, login/register/logout, pending Save/Apply (kể cả sau khi đóng form), unsave, Applications update, Profile save, ADMIN tạo USER, System Status/Crawl/Data Quality, Job Management, Delete/Restore, lazy audit và role denial. Unit tests dùng fake clients/thư mục tạm, không gọi tài nguyên AWS.

Benchmark fake SDK trên 7 trang × cold/warm = **14 mẫu** cho bộ đếm giống bản performance_after.json trước redesign, bao gồm số lần khởi tạo client, S3, DynamoDB, Athena và head/scan. Chi tiết ở ui_layout/performance_calls.json. Không bổ sung query chỉ để hiển thị chart/card; reset dùng rerun chuẩn và các cache có sẵn. Không dùng số này như đo RTT AWS thật, load test hoặc chứng nhận p95.

Các cache AWS client, Athena, user data reuse, ETag, strong revision, pagination, targeted invalidation và Athena timeout giữ nguyên. Thay đổi cache CSS chỉ áp dụng file style local, không clear SDK/data cache.

## Kiểm tra màn hình

Đã quan sát trực tiếp bằng browser và đo DOM ở 1920×1080, 1366×768; đã thử filter rỗng→reset và Login→Đăng ký→Quay lại. Sidebar 280 px, deltaCount=0, không raw HTML trong pre/code, page scrollWidth bằng viewport. Snapshot kích thước chi tiết ở ui_layout/screen_checks.json.

Ảnh dùng bản xem thử **loopback cách ly**, đọc JSON tuyển dụng local; authentication/moderation thay bằng fixture chỉ trong wrapper tạm để không chạm AWS. Không có wrapper/bypass trong source sản phẩm. Vì vậy ảnh không chứng nhận trạng thái moderation hoặc tài khoản production. Các số liệu trên ảnh là từ snapshot JSON local, không hardcode KPI vào ứng dụng.

- [Desktop 1920×1080](ui_layout/desktop_1920.png)
- [Laptop 1366×768](ui_layout/laptop_1366.png)
- [Nhãn chart trên laptop](ui_layout/laptop_charts.png)
- [Login khi được mở](ui_layout/login_form.png)

Các ảnh phản ánh thời điểm kiểm tra; dữ liệu thực có thể thay đổi. Các điều khiển toolbar nội bộ của Streamlit có thể còn nhãn tiếng Anh, và bảng có thể cần cuộn bên trong ở màn hình hẹp. Cần kiểm tra lại CSS khi nâng major version Streamlit; chưa làm cross-browser/mobile load test.

## Xác nhận phạm vi

Không xóa/reset/truncate/migrate dữ liệu; không ghi current/Parquet/S3/DynamoDB/audit. Không chạy AWS CLI/API, SSH/SSM, deploy, Nginx/HTTPS/systemd hoặc thay đổi production. Không thay quyền truy cập thật. Đã chạy lệnh `streamlit run dashboard/app.py` trên cổng loopback riêng, kiểm tra health 200 ok; SDK bị giới hạn loopback trong môi trường test. Server kiểm tra và preview (18504/18503) đã được đóng sau kiểm tra, không dừng app 8501 của người dùng hoặc EC2.

**GIAO DIỆN ĐÃ ĐƯỢC SẮP XẾP LẠI TRÊN LOCAL THEO MỘT DESIGN SYSTEM THỐNG NHẤT. KHÔNG MẤT CHỨC NĂNG, KHÔNG THAY ĐỔI DỮ LIỆU/BACKEND VÀ CHƯA DEPLOY EC2.**
