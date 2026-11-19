# Cải tiến local — 01/11/2026

## Phạm vi và trạng thái

Các thay đổi dưới đây ở source local. Không triển khai EC2, không gọi AWS để sửa tài nguyên, không gửi email thật, không chạy lại crawl/clean/publish hoặc migration dữ liệu. Các schema Athena/DynamoDB và giá trị level không đổi.

## Chức năng đã bổ sung

- Dependency trực tiếp khóa theo môi trường local đang chạy, Streamlit 1.65.0 và Plotly 7.1.0. Trước đây requirements cho phép Streamlit 1.48 (thiếu API JavaScript đồng hồ) và loại trừ Plotly 7 dù local đã dùng 7.1.0. `requirements.lock.txt` là snapshot đầy đủ của Windows/Python 3.14; cần xác nhận khả năng cài trên Python/Linux của EC2 trước deploy, không coi là đã kiểm chứng môi trường đó.
- Saved Jobs/Applications: tên vị trí, công ty, địa điểm, level tiếng Anh, mức lương; tìm kiếm, trang 10 tin; Applications có lọc trạng thái. Đọc một dataset dùng cache, không query từng thẻ.
- Lần lưu/ứng tuyển mới giữ `job_summary` trong record hiện có. Record cũ không bị migration; nếu tin cũ biến mất trước khi có snapshot, không thể phục dựng thông tin chưa lưu.
- Tin đã gỡ vẫn có thể bỏ lưu; link mở chi tiết bị vô hiệu hóa. Moderation tiếp tục kiểm tra lại trước thao tác.
- Đổi mật khẩu yêu cầu mật khẩu hiện tại; đổi/khôi phục mật khẩu và khóa/mở USER tăng `session_version`, vô hiệu hóa phiên cũ ở request tiếp theo.
- ADMIN có danh sách USER tải theo yêu cầu, tìm email, khóa/mở có xác nhận; không cho khóa ADMIN qua chức năng này.
- Giới hạn so sánh mật khẩu của tài khoản S3 đã biết: 10 lần/5 phút, dùng CAS chung giữa các phiên. Vẫn giữ giới hạn trong session. Đây không phải chống DDoS/IP hoặc hệ thống chống bot đăng ký.
- Email khôi phục và xác minh: opt-in, chưa bật vì chưa có người gửi SES. Token ngẫu nhiên 192 bit, chỉ lưu SHA256, hết hạn 10 phút, tối đa 5 lần nhập sai, gửi lại sau 60 giây. Tiêu thụ token và đổi mật khẩu trong cùng CAS. Không lưu token rõ hoặc gửi ra log. Xác minh email là trạng thái bổ sung; chưa bắt buộc với tài khoản cũ.
- Phân tích lương mở theo yêu cầu, dùng dataset đang có: chỉ khoảng có đủ hai cận hợp lệ, tách tiền tệ/đơn vị; vẽ nhóm tối thiểu 5 tin. Trung điểm khoảng đăng tuyển không phải lương thực nhận.
- Data Quality có kiểm tra level/lương bổ sung theo yêu cầu. `utils/audit_data_quality.py` tạo báo cáo drift và worksheet đánh giá thủ công, không sửa input.
- Sửa nút mở sidebar bị ẩn trên mobile khi ẩn toolbar. Menu Deploy/ba chấm vẫn ẩn.

## Kết quả dữ liệu local

892 tin; 190 có lương dạng số; 360 không xác định level; 83 tổ hợp nhiều địa điểm; không trùng job_id, không khoảng lương đảo ngược và không thiếu các trường định danh cơ bản theo kiểm tra.

39 trường hợp level khác kết quả hàm chuẩn hóa hiện tại; đây là ứng viên đối chiếu, không phải 39 lỗi được xác nhận. `docs/quality_review/summary.json` ghi hash input và thời điểm; `level_review.csv` chưa có nhãn người đánh giá. Không khẳng định độ chính xác trước khi hoàn tất gán nhãn. Dữ liệu từ ITviec không đại diện toàn bộ thị trường.

## Vận hành đã chuẩn bị, chưa kích hoạt

- `deploy/ec2/build_alerts.py` sinh `alerts.template.json` ở local: SNS email, lỗi pipeline, CPU/status check, RAM, đĩa, dữ liệu chưa publish quá 30 giờ và AWS Budget 40 USD/tháng mặc định. Budget là toàn tài khoản, không riêng project. Chưa tạo stack, chưa xác nhận subscription email.
- `health_metrics.py` mặc định chỉ in mẫu local; `--publish` mới gửi CloudWatch. RAM đọc `/proc/meminfo` trên Linux; freshness dựa trên run SUCCEEDED + published=true. Không có lịch sử thành công được coi là stale. Khi EC2 dừng, alarm missing-data có thể báo; cần thống nhất lịch chạy/nhận cảnh báo.
- `health.service` và `health.timer` phải được cài và bật khi deploy, chưa tự bật. Thêm `VNJOB_INSTANCE_ID` vào `/etc/vn-it-job-market.env`; IAM chỉ cấp PutMetricData namespace `VietnamITJobMarket/Health` trong template. Timer 5 phút. PipelineFailure dựa vào metric filter hiện có.
- CI workflow offline được chuẩn bị; chỉ chạy trên GitHub khi repository được quản lý và push. Không tự tạo repo hoặc push.

## Cần cấu hình để bật email thật

1. Chọn địa chỉ gửi và xác minh SES tại region triển khai; kiểm tra hạn chế sandbox/recipient của tài khoản.
2. Cấp `ses:SendEmail` cho IAM role, giới hạn resource là ARN identity đã xác minh và FromAddress tương ứng.
3. Đặt `[auth] email_sender`, `email_region`, rồi `email_enabled=true`; không thay secrets mẫu lên secrets thật.
4. Test bằng tài khoản thử được phép, xác nhận hết hạn, nhập sai, replay, khóa tài khoản và thu hồi session trước khi mở rộng.

Không cần gửi mật khẩu/access key vào chat. Khi chưa bật, giao diện không hiển thị nút khôi phục không hoạt động.

## Quy trình kiểm tra khôi phục (chưa chạy trên AWS)

1. Ghi nhận S3 versioning và DynamoDB PITR thực tế, RPO/RTO mong muốn; chọn version/thời điểm cần khôi phục.
2. Phục hồi vào prefix/bảng riêng tư mới trong môi trường thử, không ghi đè production.
3. Kiểm tra JSON/schema, user_id, số tài khoản, quyền, lịch sử cá nhân; đối chiếu metadata/audit moderation và revision.
4. Smoke test bằng cấu hình thử; ghi thời gian khôi phục và checksum/counts. Không xuất password_hash/email vào báo cáo công khai.
5. Chỉ chuyển cấu hình production theo một đợt bảo trì được chấp thuận, giữ đường quay lại và đồng bộ projection.

## Giới hạn còn lại

Kết quả kiểm thử, bằng chứng màn hình và số đo: [improvements/VALIDATION.md](improvements/VALIDATION.md).

- Chưa xác minh tài nguyên/cảnh báo/HTTPS/backup hiện tại trên AWS; tài liệu IP trước đây là lịch sử, không phải địa chỉ đang hoạt động được xác nhận hôm nay.
- Chưa đo RAM/CPU hoặc tải đồng thời production EC2 2 GB; benchmark offline không thay thế đo thực tế.
- S3 accounts.json vẫn là một tài liệu chung; phù hợp quy mô nhỏ nhưng không giải quyết giới hạn mở rộng của một hệ thống identity chuyên dụng.
- Gán nhãn đánh giá level cần đối chiếu nguồn bởi người đánh giá; không tự coi dự đoán của model là ground truth.
- Applications vẫn là lịch sử tự ghi nhận, không gửi CV hoặc đồng bộ ITviec.
