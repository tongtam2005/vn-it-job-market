# Soft delete — Phase 2: S3 control và Athena views

Ghi chú: Phase 3 đã được kích hoạt. DynamoDB hiện là nguồn chính cho moderation/audit; tài liệu hiện tại xem SOFT_DELETE_PHASE3.md. Nội dung bên dưới mô tả Phase 2.

## Trạng thái đã triển khai

Bucket hiện tại: `vn-it-job-market-data-381924757765-ap-southeast-1-an`.

Control và audit dùng chung một object riêng tư, mã hóa AES256:

```text
s3://vn-it-job-market-data-381924757765-ap-southeast-1-an/control/moderation/job_moderation.json
```

Trong database `vn_it_job_market` đã có:

| Đối tượng | Vai trò |
| --- | --- |
| `itviec_moderation_control` | Bảng ngoài đọc chính JSON control từ S3 |
| `itviec_deleted_jobs` | View UNNEST map job đã xóa, có lý do/người xóa/thời gian |
| `itviec_active_jobs` | View tin ACTIVE không thuộc danh sách xóa |
| `itviec_active_job_skills` | View skills chỉ từ tin trong active view |

Dashboard sử dụng hai active view khi backend S3. Job Management và kiểm tra tồn tại/restore vẫn đọc bảng nguồn `itviec_current_jobs`. Data Quality cũng kiểm tra source catalog, không dùng số lượng đã được moderation lọc. Bảng nguồn, skills view cũ, raw/history, current/clean, Parquet, collectors và export pipeline không bị sửa dữ liệu.

## Vì sao không tạo file projection riêng

Cùng JSON chứa `schema_version`, map `deleted_jobs` và mảng `audit_log`. Mỗi ghi dùng ETag/IfMatch, thử lại tối đa 5 lần khi xung đột. Athena đọc thẳng object đó qua Hive JSON SerDe, không có bản projection cần đồng bộ sau mỗi Delete/Restore. Mỗi record được serialize trên một dòng JSON; các newline trong ghi chú được escape.

Update của trạng thái và audit là một lần PutObject có điều kiện. Hai máy cùng ghi sẽ đọc lại và áp dụng thay đổi trên bản mới, không ghi đè mù hoặc làm mất audit của nhau. Lỗi quyền/token, control thiếu/sai JSON đều fail closed. App không chuyển sang bản local cũ khi S3 lỗi.

Active view chỉ trả dữ liệu nếu có đúng một control record với schema_version=1 và deleted_jobs không null. Nếu S3 control thiếu hoàn toàn, view trả rỗng thay vì hiện lại toàn bộ job. File control/prefix này không được dùng để lưu thêm JSON khác, vì Athena đọc toàn bộ LOCATION.

## Refresh các phiên đang mở

Watcher kiểm tra ETag S3 mỗi 10 giây. Khi ETag đổi, cache của jobs/skills view được xóa rồi app rerun. Sau Restore, job trở lại theo trạng thái nguồn hiện tại, không mắc trong cache view cũ. Filter control vẫn chạy ngoài cache mỗi render, và Save/Apply vẫn kiểm tra control ở backend.

Khóa local vẫn tuần tự hóa Save/Apply với moderation trên cùng host. ETag bảo vệ các cập nhật control/audit giữa host. S3 không cung cấp transaction xuyên object control và dữ liệu cá nhân: một yêu cầu Save/Apply đang chạy đồng thời trên host khác có thể để lại lịch sử đã ghi nhận khi moderation xảy ra. Job vẫn bị ẩn và các yêu cầu mới sau khi control đã đổi bị chặn. Nếu cần transaction chặt xuyên dữ liệu người dùng/moderation, đó là phạm vi DynamoDB ở phase production.

## Migration giữ dữ liệu cũ

Công cụ `dashboard/deploy_moderation_phase2.py`:

1. Kiểm tra Block Public Access, prefix S3 và metadata đối tượng đích.
2. Đọc local control dưới khóa file. Copy toàn bộ deleted_jobs/audit_log bằng IfNoneMatch; không ghi đè một remote control khác đang có dữ liệu.
3. Tạo bảng mới và ba view từ các file SQL trong `sql/`.
4. Kiểm tra số control record, số deleted rows, số nguồn ACTIVE, số public ACTIVE và số job lọt qua.
5. Ghi marker `data/control/moderation_s3_active.json`, sau đó kích hoạt `[moderation]` trong secrets.toml. Local JSON cũ được giữ nguyên làm bản lịch sử, không tiếp tục được ghi/đọc qua backend local mặc định.

Marker chặn các request local cũ đã chờ khóa trong lúc migration để chúng không ghi dữ liệu vào bản control cũ sau khi chuyển S3. Chạy lại deployment sẽ dùng remote hiện tại, không tái tạo control rỗng hoặc nhập lại audit cũ. Table/view khác cấu hình/SQL không được tự ghi đè. View có nhãn quản lý và hai checksum (SQL nguồn và SQL do Athena chuẩn hóa) để kiểm tra triển khai lại.

Trên Windows, file watcher có thể chặn os.replace cho secrets.toml. Công cụ ưu tiên atomic replace; nếu Windows từ chối, tạo bản sao secrets.toml.phase2.bak trước khi cập nhật file tại chỗ. Backup chứa cùng mức thông tin nhạy cảm như secrets và đã được gitignore, không đưa vào source ZIP.

## Cấu hình các máy chạy app

```toml
[moderation]
backend = "s3"
s3_bucket = "vn-it-job-market-data-381924757765-ap-southeast-1-an"
s3_prefix = "control/moderation/"
```

S3 là mặc định production nếu chưa có phần moderation. Chế độ local chỉ dùng khi cấu hình rõ backend="local" cho môi trường phát triển/Phase 1 chưa migration. Không chuyển production về file local cũ: trạng thái trên S3 có thể đã có Delete/Restore mới hơn. Máy đã có marker migration sẽ từ chối backend local cũ.

Credentials theo cơ chế AWS hiện có. `config/moderation_iam_policy.json` là quyền runtime bổ sung cho control và metadata view mới, không thay thế quyền S3/Athena/Glue hiện có. Runtime không cần DeleteObject trên control. Provisioning cần thêm quyền tạo/cập nhật metadata Glue/Athena và đọc Block Public Access; công cụ không tự tạo IAM user/role hoặc thay đổi bucket policy.

```powershell
python dashboard/deploy_moderation_phase2.py
python -m streamlit run dashboard/app.py
```

Không thay bucket/prefix bằng sửa cấu hình đơn thuần khi dữ liệu đã có. Cần migration được kiểm tra giữa hai vùng lưu.

## Kiểm thử

```powershell
python -m unittest discover -s tests -p 'test_*.py' -v
python tests/ui_moderation_smoke.py
python dashboard/verify_deployment.py
python dashboard/verify_moderation_athena.py
```

Unit tests kiểm tra migration giữ audit, xung đột local/remote, hai host ghi cùng lúc, Delete/Restore dùng chung document, control thiếu/AccessDenied/JSON lỗi, factory S3 và filter public, marker chặn writer cũ, cấu hình giữ auth, fallback Windows và kiểm tra metadata ownership.

UI smoke dùng file tạm, không xóa job thật. `verify_deployment.py` đọc S3 và chạy Dashboard với Athena thật. `verify_moderation_athena.py` tạo một object/bảng tạm duy nhất với control mẫu có Unicode/newline, kiểm tra Hive JSON map/struct/boolean rồi dọn đúng object/bảng tạm do nó tạo. Công cụ này không thay control thật, raw/history hoặc Parquet.

Khi triển khai, 822 source ACTIVE tương ứng 822 public ACTIVE, 0 override xóa và 0 job lọt qua. Đây là số tại thời điểm kiểm tra, không phải số cố định cho các lần crawl sau.

## Phase tiếp theo

DynamoDB và audit log riêng nếu cần mở rộng, transaction đa thực thể hoặc tránh JSON/audit tăng kích thước. Chưa thực hiện trong Phase 2.

Tài liệu AWS: [Hive/JSON SerDe](https://docs.aws.amazon.com/athena/latest/ug/json-serde.html), [JSON trên từng dòng](https://docs.aws.amazon.com/athena/latest/ug/parsing-json-data.html), [conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html).

