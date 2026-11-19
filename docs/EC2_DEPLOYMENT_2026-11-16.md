# Triển khai EC2 ngày 16 tháng 11 năm 2026

Đã triển khai source local lên EC2 i-0e6d841407d7baa32 tại Singapore. Địa chỉ được xác minh: https://47.128.13.35 (IP tự cấp, có thể đổi khi Stop/Start).

Release SHA256: 6f46e690672dc152d9171ace9feb5e96535f3f4065a4ab081e5e400f1f95badb. Có 132 file được kiểm checksum khớp sau triển khai. Backup source trước cập nhật: /var/backups/vnjob-deploy/6f46e690672dc152d9171ace9feb5e96535f3f4065a4ab081e5e400f1f95badb. Giữ môi trường Python cũ vì requirements không đổi; pip check PASS.

Cập nhật gồm: menu ADMIN còn 8 trang sau khi bỏ trang Việc làm đã xóa riêng và Trạng thái thu thập dữ liệu; đăng nhập/đăng ký bằng hộp thoại; quản lý người dùng có cột thao tác và form đổi trạng thái/mật khẩu; chất lượng dữ liệu local hiển thị 9 nhóm trực tiếp, không tính điểm hoặc chọn Athena; giờ cập nhật Việt Nam; biểu đồ 2 hàng × 3; nhận diện kinh nghiệm không yêu cầu.

Đã tạm dừng timer trong lúc thay source, xác nhận pipeline không chạy, khóa pipeline và khởi động lại dashboard. So sánh checksum ba file dữ liệu canonical local, secrets, env và unit HTTPS trước/sau: không thay đổi. Không chạy migration, reset tài khoản, hoặc crawler thủ công. Quy tắc kinh nghiệm mới áp dụng khi pipeline xử lý lại, không tự đổi dataset production trong đợt triển khai.

Nghiệm thu: dashboard 0 exception/0 error, 8 chỉ số và 1 bảng; signup dialog và giờ Việt Nam hiển thị đúng; ADMIN 8 trang; trang chất lượng có 9 nhóm, không có bộ chọn nguồn/điểm; bảng người dùng có cột thao tác. Các kiểm tra tài khoản là đọc và phiên ADMIN thử được khởi tạo để kiểm tra hiển thị, không đổi mật khẩu hay trạng thái thật.

HTTPS bên ngoài xác thực chứng chỉ thành công, HTTP 200; health 200 ok; HTTP chuyển hướng 301 về HTTPS. Dashboard, pipeline timer, projection timer, operations timer và certbot timer đều active. Lượt kế tiếp: 02:00 ngày 17/11/2026 giờ Việt Nam.

Các lần chạy script nghiệm thu đầu có lỗi assertion/đường dẫn của script kiểm tra, không phải lỗi source triển khai; đã điều chỉnh và chạy lại thành công. Chưa thay các cảnh báo deprecation use_container_width; không làm nghiệm thu thất bại.

Trước deploy: 144 unit tests, 6 UI suites và clock test PASS tại local.
