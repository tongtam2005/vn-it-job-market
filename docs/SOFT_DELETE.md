# Soft delete job — Phase 1

Ghi chú: Phase 2 đã triển khai S3 control và Athena views. Tài liệu này mô tả thiết kế Phase 1; cấu hình hiện tại xem SOFT_DELETE_PHASE2.md.

## Kết quả

ADMIN có Job Management (tìm kiếm/lọc/xem/xóa), Deleted Jobs, Audit Log, Data Quality và Crawl Status, bên cạnh System Status và User Management. USER/GUEST không được gọi thao tác xóa/restore hoặc xem dữ liệu moderation; service kiểm tra lại tài khoản/role từ backend, không nhận admin_user_id từ UI.

Luồng xóa: ADMIN chọn job → Xóa job… → dialog hiện title/company/job_id → chọn lý do, thêm ghi chú → Xác nhận xóa. Chọn Other bắt buộc ghi chú. Hủy hoặc đóng dialog không tạo bản ghi hoặc audit. Job ID được tra lại trên Athena trước khi xóa; thiếu job hoặc đã xóa thì báo lỗi. Quyền ADMIN được kiểm tra lại sau truy vấn nguồn.

## Kiến trúc

Dữ liệu tuyển dụng tiếp tục qua ITviec → Current/History → Clean → Parquet → S3 → Glue → Athena. Các hàm/query Athena đang có được chuyển nguyên logic sang `dashboard/job_data.py` để public dashboard và admin dùng chung. Không UPDATE/DELETE row Athena, không sửa table/view/schema, không viết lại Parquet và không sửa collector.

File `data/control/job_moderation.json` là override nội bộ, gồm:

```json
{
  "schema_version": 1,
  "deleted_jobs": {
    "itviec_example": {
      "job_id": "itviec_example",
      "title": "Data Engineer",
      "company": "ABC",
      "location": "Hà Nội",
      "status": "DELETED",
      "is_deleted": true,
      "previous_status": "ACTIVE",
      "deleted_at": "2026-10-27T10:00:00+07:00",
      "deleted_by": "admin_user_id",
      "reason": "Spam",
      "details": "Ghi chú của ADMIN"
    }
  },
  "audit_log": [
    {
      "event_id": "unique-event-id",
      "action": "DELETE_JOB",
      "job_id": "itviec_example",
      "admin_user_id": "admin_user_id",
      "timestamp": "2026-10-27T10:00:00+07:00",
      "old_status": "ACTIVE",
      "new_status": "DELETED",
      "reason": "Spam"
    }
  ]
}
```

File JSON được tạo tự động ở lần moderation thành công đầu tiên. Đọc control chưa khởi tạo chỉ trả danh sách rỗng; không tự xóa trạng thái đã có. `raw/`, `history/`, current/clean và Parquet được giữ nguyên. Tài khoản, Saved Jobs, Applications, Profile vẫn lưu trên S3 như trước; file moderation cục bộ là dữ liệu riêng của Phase 1.

Mỗi update dùng khóa liên tiến trình và atomic replace. Trạng thái và audit được ghi trong cùng một document nên không có tình huống xóa thành công nhưng quên audit. Nếu đọc control lỗi/sai cấu trúc, app dừng hiển thị/thao tác job thay vì bỏ qua override. File control đang sử dụng được gitignore; cần sao lưu và giữ nguyên khi cập nhật code. Audit này chưa phải log chống sửa bởi người có quyền truy cập đĩa.

## Hiển thị và chống crawler khôi phục ngoài ý muốn

Athena job data có cache nhưng filter control chạy lại trên mỗi lần render. Dashboard, tìm kiếm, biểu đồ, Top Skills/Companies, danh sách, detail chỉ dùng job ACTIVE và không có override xóa. Nếu nguồn có is_deleted, giá trị true cũng bị loại. Watcher kiểm tra file mỗi 10 giây để rerun các phiên đang mở khi moderation thay đổi; dữ liệu trên tab đang mở có thể chậm tối đa khoảng 10 giây. Không query Athena mỗi tick nếu cache vẫn hợp lệ.

Save/Apply kiểm tra lại control trong backend, không chỉ ẩn nút. Khóa moderation được giữ qua thao tác kiểm tra và ghi dữ liệu cá nhân để tránh trang cũ vượt qua trạng thái xóa. USER vẫn có thể bỏ lưu một job đã ẩn. Saved Jobs đang có không bị xóa khỏi S3 nhưng bị ẩn trên trang. Application History vẫn giữ lịch sử, báo tin đã gỡ và khóa nút mở job; không cho ứng tuyển mới.

Crawler chạy lại vẫn ghi dữ liệu pipeline như trước, nhưng override không bị crawler thay đổi, nên job không xuất hiện lại. Chỉ ADMIN Restore mới bỏ override. Audit được giữ sau Restore. Nếu nguồn lúc đó là EXPIRED thì vẫn không hiện trên public; nếu không còn trong current, audit ghi NOT_IN_CURRENT, không tự bịa job ACTIVE hoặc lấy bản snapshot cũ làm dữ liệu tuyển dụng.

## Cách dùng

```powershell
python -m pip install -r requirements.txt
python -m streamlit run dashboard/app.py
```

Cần Streamlit >=1.48 cho dialog có callback khi đóng. Đăng nhập ADMIN → Job Management → tìm/lọc → chọn job → Xóa job… → nhập lý do và xác nhận. Sang Deleted Jobs để xem deleted_at/deleted_by/reason và Restore. Audit Log nằm trong tab Job Management.

Data Quality kiểm tra dữ liệu ACTIVE nguồn từ Athena (kể cả tin moderation đang ẩn) và hiển thị số override. Crawl Status hiển thị batch và summary NEW/UPDATED/EXPIRED gần nhất trên máy chạy app, có ghi rõ đây là log cục bộ; không khẳng định trạng thái crawler trên máy chủ khác.

## Kiểm thử

```powershell
python -m unittest discover -s tests -p 'test_*.py' -v
python tests/ui_moderation_smoke.py
```

Tests dùng file tạm, kiểm tra ADMIN/USER/GUEST, giả mạo role, thu hồi quyền trong lúc truy vấn, xóa trùng/ID không tồn tại, lý do bắt buộc, audit/restore, crawler tái xuất hiện, stale Save/Apply, lỗi control/disk, ghi từ nhiều tiến trình, dialog confirmation/cancel và Restore. UI smoke không ghi/xóa job thật hoặc ghi lên AWS.

Dashboard với S3/Athena thật đã được kiểm tra bằng `dashboard/verify_deployment.py`; không thực hiện moderation trên job thật để thử nghiệm.

## Các phase tiếp theo

Phase 1 này áp dụng cho một máy/checkout có đĩa lưu bền vững. File control phải được chia sẻ bởi các tiến trình cùng máy; không tự đồng bộ giữa các máy chủ độc lập. Không triển khai nhiều host hoặc ổ tạm rồi kỳ vọng moderation được giữ/đồng bộ. Các truy vấn Athena ngoài ứng dụng vẫn nhìn thấy source job vì override hiện ở lớp ứng dụng.

Phase 2: đồng bộ control lên S3 và tạo Athena view loại job đã xóa. Chưa thực hiện để giữ phạm vi thay đổi nhỏ như yêu cầu. Phase 3: DynamoDB và audit log riêng nếu cần mở rộng.

Tài liệu dialog: https://docs.streamlit.io/develop/api-reference/execution-flow/st.dialog

