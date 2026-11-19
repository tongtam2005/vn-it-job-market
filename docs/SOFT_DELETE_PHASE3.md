# Job moderation — Phase 3: DynamoDB state và audit

## Đã triển khai trên AWS

Ngày kiểm tra: 28/10/2026. Region: `ap-southeast-1`.

| Dữ liệu | Nơi lưu |
| --- | --- |
| Trạng thái soft delete/restore, metadata revision | DynamoDB `vn-it-job-market-moderation` |
| Audit từng event | DynamoDB `vn-it-job-market-moderation-audit` |
| Snapshot phục vụ Athena | S3 `control/moderation/job_moderation.json` |
| Bản gốc control/audit Phase 2 | S3 `control/moderation-backups/phase2-<sha256>.json` |
| Tài khoản, Saved Jobs, Applications, Profile | Giữ nguyên trên S3 `users/` |
| Raw, pipeline history, current/clean và Parquet | Giữ nguyên kiến trúc dữ liệu tuyển dụng |

Hai bảng DynamoDB dùng PAY_PER_REQUEST, bật Deletion Protection và Point-in-Time Recovery. Dữ liệu DynamoDB được mã hóa theo cơ chế mặc định của AWS. On-demand và PITR được tính phí theo mức sử dụng/dung lượng của AWS; công cụ không tạo máy chủ, Lambda hoặc dịch vụ chạy nền riêng.

Dashboard vẫn public. ADMIN vẫn phải qua role check trong service trước khi Delete, Restore, đọc audit hoặc đồng bộ thủ công. UI không nhận admin_user_id do trình duyệt cung cấp. Chưa chuyển Authentication sang Cognito; mật khẩu/role và dữ liệu cá nhân tiếp tục dùng mô hình S3 đã có.

## Data model đơn giản

State table dùng khóa `record_id`:

- `META#CONTROL`: status READY/IMPORTING, revision, deleted_count, audit_count, migration_id, source_digest, đường dẫn backup và projection.
- `JOB#<job_id>`: version, is_deleted, payload chứa metadata job xóa hoặc kết quả Restore.

Restore giữ row với is_deleted=false để kiểm tra version cho lần thao tác sau. Không xóa row audit. Source job trong data lake không thay đổi.

Audit table dùng partition key `event_group="AUDIT"`, sort key `event_key="<revision 20 chữ số>#<event_id>"`. Mỗi event là một item riêng, gồm action, job_id, admin_user_id, timestamp, old_status/new_status, reason và metadata job. Revision tạo thứ tự commit, không phụ thuộc đồng hồ hoặc UUID. Audit cũ giữ nguyên nội dung từng event; ordinal cũ quyết định revision nhập dữ liệu, kể cả event cũ không có event_id.

UI đọc audit bằng Query phân trang 50 event; không Scan và không đưa toàn bộ audit vào mỗi lần đọc trạng thái job. Hai nút Audit trước/Audit tiếp duyệt lịch sử. Quyền IAM runtime bổ sung không cấp UpdateItem/DeleteItem lên audit; ứng dụng Put event với điều kiện chưa tồn tại. Đây là append-only theo logic ứng dụng, không phải cơ chế WORM chống người có toàn quyền AWS sửa dữ liệu.

## Transaction Delete/Restore

1. Service kiểm tra ADMIN, tra job nguồn từ Athena, kiểm tra trạng thái hiện tại và lý do.
2. Đọc metadata/row job bằng ConsistentRead.
3. Gửi một TransactWriteItems gồm ba action:
   - Update META nếu status READY và revision vẫn đúng bản vừa đọc.
   - Put trạng thái JOB với điều kiện version cũ/chưa tồn tại.
   - Put audit nếu khóa event chưa tồn tại.
4. Hoặc cả ba cùng thành công, hoặc không action nào được ghi. Counter và audit không bị tách khỏi trạng thái.
5. Khi xung đột, đọc lại rồi thử tối đa 5 lần. Nếu mất phản hồi thành công, kiểm tra audit bằng strongly consistent GetItem để không ghi event lần hai. ClientRequestToken được tạo từ event_id và revision thử nghiệm, phù hợp cửa sổ idempotency của DynamoDB.

Không dùng một JSON audit tăng vô hạn làm nơi ghi chính nữa. Raw/history/Parquet không bị Delete/Update.

## Đọc public nhất quán

Dashboard và các chức năng cá nhân đọc DynamoDB làm nguồn quyền hiển thị. Với danh sách job, BatchGetItem dùng ConsistentRead và chia tối đa 100 key/request; có retry UnprocessedKeys, không dùng kết quả thiếu. Revision được kiểm tra trước/sau để phát hiện moderation thay đổi giữa các batch. Khi deleted_count=0 và revision ổn định, không cần đọc hàng trăm key không có trạng thái xóa.

Job detail/Save/Apply kiểm tra trực tiếp row job. Không đọc audit cho các kiểm tra public này. Sự cố DynamoDB hoặc thiếu metadata READY sẽ chặn hiển thị/thao tác job, không quay về control local/S3 cũ.

Save/Apply, tài khoản và hồ sơ vẫn nằm trên S3 theo lựa chọn của project. Transaction Phase 3 chỉ bao trùm state moderation + audit, không bao trùm dữ liệu cá nhân S3. Một thao tác cá nhân đang chạy trên host khác có thể để lại lịch sử cùng lúc moderation xảy ra; các yêu cầu mới sau khi trạng thái xóa đã commit bị chặn. Muốn transaction xuyên dữ liệu cá nhân cần một migration nghiệp vụ riêng, chưa nằm trong phase này.

## Snapshot S3 cho Athena

DynamoDB là nguồn chính; S3 là projection, chứa schema_version=2, backend=DYNAMODB, revision, source_table, audit_table, migration_id và deleted_jobs. audit_log trong snapshot để rỗng vì audit hiện ở bảng riêng.

Publisher dùng IfMatch/IfNoneMatch trên S3, kiểm tra revision và không xuất snapshot cũ ghi đè bản mới hơn. Nếu DynamoDB đã commit mà S3 ghi lỗi, UI báo rõ snapshot đang chờ, không làm lại transaction hoặc tạo thêm audit. Watcher mỗi 10 giây thử đồng bộ lại và dùng revision/ETag để xóa cache, kể cả khi Restore đã commit trước đó nhưng S3 chỉ được sửa sau.

Trong Admin → Job Management có **Đồng bộ snapshot Athena** để thử lại thủ công. Native audit/state vẫn giữ khi projection lỗi.

Athena là projection nên có thể chậm khi S3/API gặp lỗi. Filter DynamoDB trong ứng dụng vẫn ẩn job đã xóa dù query/cache Athena còn dữ liệu cũ. Restore có thể chưa hiện lại đến khi snapshot được đồng bộ. Không có transaction nguyên tử xuyên DynamoDB và S3/Athena, và không khẳng định query Athena bên ngoài ứng dụng luôn tức thời như DynamoDB.

## Giữ tương thích Athena

Có bảng/view mới:

- `itviec_moderation_control_v3`
- `itviec_deleted_jobs_v3`
- `itviec_active_jobs_v3`
- `itviec_active_job_skills_v3`

Các tên cũ `itviec_deleted_jobs`, `itviec_active_jobs`, `itviec_active_job_skills` vẫn tồn tại, làm alias với cùng các cột đến v3. Query của dashboard/các consumer cũ giữ tên view; bảng nguồn `itviec_current_jobs` và schema Parquet không đổi. Cache jobs/skills có backend trong cache key để tránh mang kết quả Phase 2 sang backend mới.

## Migration và phục hồi triển khai dở

```powershell
python dashboard/deploy_moderation_phase3.py
```

Công cụ tạo/kiểm tra ownership và schema bảng, chờ ACTIVE/PITR, chuẩn bị metadata v3 và kiểm tra alias đích trước khi đóng ghi Phase 2.

Control Phase 2 được copy nguyên byte sang backup theo checksum. Sau đó một PutObject có điều kiện chuyển schema lên 2 với backend DYNAMODB_MIGRATING. Client Phase 2 yêu cầu schema 1 sẽ từ chối đọc/ghi; client đã lấy ETag cũ cũng không thể ghi đè sau fence. Trong đoạn chuyển này, app có thể tạm không hiển thị job để không dùng trạng thái xóa thiếu.

State và từng event được nhập bằng conditional Put; record đã có nhưng khác nội dung sẽ bị từ chối. Mọi record nhập đều được đọc kiểm tra trước khi META chuyển IMPORTING → READY. Sau đó xuất snapshot, chuyển alias, kiểm tra DynamoDB/S3/Athena cùng revision và kích hoạt backend.

Chạy lại sẽ tiếp tục migration đang dở hoặc dùng dữ liệu READY hiện tại, không nhập lại tombstone cũ đè lên Restore mới. Bản backup S3 và audit cũ không bị xóa. Cấu hình auth được giữ nguyên; secrets.toml.phase3.bak được gitignore và không đóng gói source. PITR có thể phục hồi dữ liệu bảng theo thời điểm nhưng cần quy trình kiểm tra/chuyển bảng riêng.

Không có rollback tự động. Không copy control Phase 2 đè lên snapshot schema 2 hoặc đổi backend về S3/local để quay lui: sẽ bỏ qua các event DynamoDB mới và client cũ bị fence. Cần migration ngược được kiểm tra nếu thực sự muốn đổi nguồn chính.

## Cấu hình và quyền

```toml
[moderation]
backend = "dynamodb"
s3_bucket = "vn-it-job-market-data-381924757765-ap-southeast-1-an"
s3_prefix = "control/moderation/"
dynamodb_table = "vn-it-job-market-moderation"
audit_table = "vn-it-job-market-moderation-audit"
region = "ap-southeast-1"
```

DynamoDB là backend mặc định mới. Các backend legacy chỉ dành cho môi trường phát triển hoặc migration phù hợp. Native metadata ràng buộc project, audit table và vùng projection để không trộn nhầm nguồn.

`config/moderation_dynamodb_iam_policy.json` là quyền runtime bổ sung, không thay thế quyền auth/users, Athena/Glue/S3 hiện có. Transaction dùng quyền PutItem/UpdateItem với condition `dynamodb:EnclosingOperation=TransactWriteItems`; không có một quyền IAM tên TransactWriteItems cần thêm vào policy. Provisioning cần quyền admin tạo/tag bảng, bật bảo vệ/PITR, ghi seed và quản lý các view. Công cụ không tự tạo IAM user/role hoặc sửa bucket policy.

## Kiểm thử và kiểm tra thực tế

```powershell
python -m unittest discover -s tests -p 'test_*.py' -v
python tests/ui_moderation_smoke.py
python tests/ui_registration_smoke.py
python dashboard/verify_deployment.py
python dashboard/verify_dynamo_transactions.py
```

Unit tests gồm atomic transaction, xung đột giữa host, mất phản hồi thành công, không tạo audit trùng, phân trang đúng thứ tự commit, batch mạnh/UnprocessedKeys, thay đổi revision, projection lùi revision, projection lỗi rồi thử lại, migration/audit cũ, source đổi trước fence, chạy lại sau Restore và chặn nhầm nguồn.

`verify_dynamo_transactions.py` dùng hai bảng và một snapshot tạm riêng, kiểm tra transaction thật, batch read, restore, audit phân trang và projection rồi dọn đúng tài nguyên tạm được tạo. Không thực hiện Delete/Restore trên job thật.

Khi kích hoạt: 822 job source ACTIVE, 822 public ACTIVE, 0 job lọt qua; hai bảng ACTIVE/PAY_PER_REQUEST, Deletion Protection=true, PITR=ENABLED. Đây là kết quả tại thời điểm triển khai, không phải số cố định của dataset.

Thiết kế metadata revision và audit partition hiện phù hợp lưu lượng moderation của project. Chưa shard metadata/audit cho lưu lượng ghi rất lớn; chưa thêm DynamoDB Streams/Lambda cho projection. Watcher/commit của app hoặc nút đồng bộ thực hiện publication. Khi app tắt và có thay đổi từ công cụ khác, cần chạy đồng bộ trước khi dựa vào Athena snapshot.

Tài liệu AWS: [Transactions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html), [Read consistency](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html), [Transaction IAM](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis-iam.html), [PITR](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Point-in-time-recovery.html).
