"""Vietnamese presentation labels. Never use these values for persistence or RBAC."""
import re

# Job level values are industry terms: display the source value unchanged.
EMPLOYMENT_LABELS = {"Full-time": "Toàn thời gian", "Part-time": "Bán thời gian", "Contract": "Hợp đồng",
    "Temporary": "Tạm thời", "Internship": "Thực tập", "Freelance": "Tự do"}
ROLE_LABELS = {"GUEST": "Khách", "USER": "Người dùng", "ADMIN": "Quản trị viên"}
JOB_STATUS_LABELS = {"ACTIVE": "Đang hoạt động", "DELETED": "Đã xóa", "EXPIRED": "Hết hạn",
                     "NEW": "Mới", "UPDATED": "Đã cập nhật", "UNCHANGED": "Không thay đổi",
                     "NOT_IN_CURRENT": "Không còn trong dữ liệu hiện tại", "UNKNOWN": "Chưa xác định"}
APPLICATION_STATUS_LABELS = {"SAVED": "Đã lưu", "APPLIED": "Đã ứng tuyển", "INTERVIEW": "Phỏng vấn",
                             "REJECTED": "Bị từ chối", "ACCEPTED": "Được chấp nhận"}
PIPELINE_STATUS_LABELS = {"SUCCESS": "Thành công", "SUCCEEDED": "Thành công", "FAILED": "Thất bại",
    "SKIPPED": "Đã hoàn tất hôm nay, bỏ qua lượt trùng", "RUNNING": "Đang chạy", "PENDING": "Đang chờ", "READY": "Sẵn sàng", "ONLINE": "Đang kết nối",
    "CONFIGURED": "Đã cấu hình", "ERROR": "Lỗi", "UNKNOWN": "Chưa xác định"}
STAGE_LABELS = {"PREFLIGHT": "Kiểm tra ban đầu", "DISCOVERY": "Tìm liên kết", "CRAWL": "Thu thập dữ liệu",
    "SYNC_CURRENT": "Đồng bộ dữ liệu hiện tại", "CLEAN": "Làm sạch", "PARQUET": "Xuất Parquet",
    "COMMIT_LOCAL": "Hoàn tất dữ liệu trên máy", "PUBLISH": "Xuất bản", "FINISHED": "Đã kết thúc"}
ACTION_LABELS = {"DELETE_JOB": "Xóa việc làm", "RESTORE_JOB": "Khôi phục việc làm"}
ERROR_LABELS = {"ValueError": "Dữ liệu không hợp lệ", "RuntimeError": "Lỗi thực thi",
    "TimeoutError": "Quá thời gian", "ClientError": "Yêu cầu AWS thất bại", "OSError": "Lỗi đọc hoặc ghi",
    "CalledProcessError": "Một bước xử lý thất bại", "CancelledByAdmin": "Quản trị viên đã dừng thủ công",
    "ProcessInterrupted": "Tiến trình bị gián đoạn"}
DELETE_REASON_LABELS = {"Duplicate": "Trùng dữ liệu", "Invalid data": "Dữ liệu không hợp lệ",
    "Spam": "Tin tuyển dụng không phù hợp", "Wrong parsing": "Lỗi thu thập dữ liệu",
    "Manual moderation": "Quản trị viên ẩn thủ công", "Other": "Khác", "Chọn lý do": "Chọn lý do"}
FIELD_LABELS = {"job_id": "Mã việc làm", "title": "Vị trí tuyển dụng", "company": "Công ty",
    "level": "Cấp bậc",
    "location": "Địa điểm", "status": "Trạng thái", "deleted_at": "Thời gian xóa", "deleted_by": "Người xóa",
    "reason": "Lý do", "details": "Ghi chú", "action": "Thao tác", "admin_user_id": "Người thực hiện",
    "timestamp": "Thời gian", "old_status": "Trạng thái cũ", "new_status": "Trạng thái mới",
    "event_id": "Mã thao tác", "url": "Liên kết", "error": "Lỗi", "processed_at": "Thời gian xử lý",
    "snapshot_complete": "Ảnh chụp đầy đủ", "incoming_count": "Số việc làm nhận vào", "new_count": "Số việc làm mới",
    "updated_count": "Số việc làm cập nhật", "unchanged_count": "Số việc làm không đổi",
    "expired_count": "Số việc làm hết hạn", "purged_count": "Số việc làm quá 6 tháng đã xóa", "current_count": "Tổng việc làm hiện tại"}


def label(value, mapping):
    return mapping.get(value, value) if isinstance(value, str) else value


def display_frame(frame):
    """Copy before translating; callers retain original columns/values for actions."""
    result = frame.copy()
    for column in result.columns:
        mapping = (DELETE_REASON_LABELS if column == "reason" else ACTION_LABELS if column == "action"
                   else {**JOB_STATUS_LABELS, **APPLICATION_STATUS_LABELS, **PIPELINE_STATUS_LABELS}
                   if column in ("status", "old_status", "new_status", "Trạng thái") else None)
        if mapping:
            result[column] = result[column].map(lambda value: label(value, mapping))
        elif column == "snapshot_complete":
            result[column] = result[column].map(lambda value: "Có" if value else "Không")
    return result.rename(columns=FIELD_LABELS)


def message_vi(error):
    text = str(error)
    if text == "Tên đăng nhập hoặc email đã được sử dụng.":
        return "Email này đã được đăng ký."
    if text == "Mật khẩu không khớp.":
        return "Mật khẩu xác nhận không khớp."
    for before, after in (("Kết nối lại AWS", "Thử lại kết nối"), ("Job ID", "Mã việc làm"), ("username cũ", "tên đăng nhập cũ"), ("Dashboard", "tổng quan thị trường"),
                          ("Job", "Việc làm"), ("job", "việc làm"), ("audit log", "nhật ký thao tác"),
                          ("snapshot", "bản dữ liệu"), ("override", "thiết lập ghi đè"), ("Other", "Khác"),
                          ("Backend", "Cơ chế lưu trữ"), ("backend", "cơ chế lưu trữ"), ("Control", "Dữ liệu kiểm duyệt"),
                          ("control", "dữ liệu kiểm duyệt"), ("Transaction", "Giao dịch"), ("Audit", "Nhật ký thao tác"),
                          ("audit", "nhật ký thao tác"), ("Moderation", "Kiểm duyệt"), ("moderation", "kiểm duyệt"),
                          ("tombstone", "bản ghi đã xóa"), ("metadata", "siêu dữ liệu"),
                          ("Projection", "Bản dữ liệu đồng bộ"), ("watcher", "bộ theo dõi"), ("batch", "đợt xử lý"),
                          ("File", "Tệp"), ("file", "tệp"), ("Local", "Cục bộ"), ("local", "cục bộ"),
                          ("migration", "chuyển đổi dữ liệu"), ("Phase", "giai đoạn"), ("dynamodb", "DynamoDB")):
        text = re.sub(r"\b" + re.escape(before) + r"\b", lambda _: after, text)
    for mapping in (ROLE_LABELS, JOB_STATUS_LABELS, APPLICATION_STATUS_LABELS):
        for before, after in mapping.items():
            text = re.sub(r"\b" + before + r"\b", lambda _: after, text)
    return text
