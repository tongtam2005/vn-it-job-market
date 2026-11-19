# Rà soát và dọn source local — Vietnam IT Job Market

> Ghi chú sau đợt chuẩn hóa tiếp theo: đây là inventory lịch sử trước rename/archive. Trang `dashboard/pages/1_System_Status.py` hiện là `dashboard/pages/system_status.py`; 7 snapshot ZIP/FULL_CODE trước đây ở `docs/` hiện nằm trong `docs/archive/source_snapshots/`. Các log kiểm thử liệt kê tại đây được đánh giá lại trong [CLEANUP_REFACTOR_PLAN.md](CLEANUP_REFACTOR_PLAN.md). Giữ nguyên các bảng cũ làm bằng chứng theo thời điểm.

Ngày rà soát: 31/10/2026. Phạm vi: `E:\vn-it-job-market`.

**CHỈ DỌN SOURCE LOCAL. KHÔNG XÓA DỮ LIỆU AWS. KHÔNG DEPLOY EC2.**

## Phạm vi, phương pháp và giới hạn

Báo cáo này được tạo trước khi xóa cache/chỉnh import. Chỉ dọn các mục SAFE đã có bằng chứng bên dưới. Không chuyển archive, không xóa source, test, tài liệu, migration, cấu hình hoặc dữ liệu. Các mục LIKELY SAFE/REVIEW đều giữ nguyên.

Đã kiểm kê toàn cây thư mục local (kích thước logic, không phải dung lượng chiếm dụng NTFS), phân tích AST Python, import kể cả trong hàm, alias, đường dẫn string, subprocess/importlib, PowerShell, shell, Streamlit navigation, systemd, SQL, JSON CloudFormation, hướng dẫn Markdown và danh sách file của trình đóng gói. Đã so sánh byte từng entry trong bốn ZIP tài liệu với source hiện tại; không extract hoặc chạy ZIP.

Không chạy collector/processor/migration/provision/deploy/live verification. Không gọi AWS API, CLI, SSH/SSM hoặc truy cập EC2. Kiểm thử dùng client giả và thư mục tạm. Chỉ kiểm kê metadata của `.venv`, không đọc/nghiên cứu từng thư viện bên thứ ba. Không đưa nội dung secrets, account/hash/password/token vào báo cáo; secrets chỉ được đối chiếu SHA256 tại máy.

Static analysis không chứng minh được mọi cách gọi động ngoài project hoặc script người dùng chưa lưu vào đây. Vì vậy file CLI/manual không có caller vẫn được giữ. Không kiểm tra config production hiện tại và không suy ra trạng thái tài nguyên AWS từ source local.

Chi tiết máy đọc: `docs/cleanup_audit.json` gồm số lượng/kích thước, import edges, vị trí tham chiếu đường dẫn, ứng viên import thừa, đối chiếu ZIP và checksum bảo vệ dữ liệu. Các bản FULL_CODE có source nhúng được đọc nhưng không dùng làm bằng chứng runtime. Không tính `.venv` là source ứng dụng.

## Kết luận về các luồng đang dùng

- Entrypoint: `dashboard/app.py` được gọi bởi `deploy/ec2/streamlit.service` và tài liệu. Navigation dùng `st.Page("market_dashboard.py")`, `st.Page("pages/1_System_Status.py")` cùng callable từ personal_pages/job_management/admin_monitoring. Page tên tiếng Anh trong đường dẫn vẫn hiển thị tiếng Việt; không phải page cũ bị bỏ quên.
- Authentication: auth → user_storage → S3Store; registration → passwords + user_storage; personal_pages → personal_service; job_components → job_actions. Bootstrap, reset và audit tài khoản phục vụ các việc khác nhau; đăng ký public và ADMIN tạo USER là hai luồng chủ đích, không phải duplicate.
- Moderation: mặc định trong moderation_config là DynamoDB; factory vẫn hỗ trợ explicit local/s3. Phase 3 dùng ModerationStore làm local process/file gate, dùng error_code của s3_moderation_store. Phase 3 migration import atomic_text/mark_view_owned/sql_fingerprint/verify_existing_table/PREFIX từ Phase 2 và đọc SQL Phase 2 để kiểm tra trước khi đổi alias. Không thể xóa các file Phase 1–2.
- Pipeline: pipeline.service → deploy/ec2/run_pipeline.py → discover + batch collector qua subprocess; batch collector import collect_job từ itviec_collector; runner load_module sync_itviec_current bằng importlib và gọi clean/export. run_itviec_batches là runner tương tác local, khác runner systemd: nó sync theo từng batch; không được coi là thay thế tương đương.
- Projection: projection.service → sync_moderation_projection.py → factory DynamoDB → moderation_projection. Cần giữ worker và timer.
- Đóng gói: build_release và các exporter duyệt toàn thư mục. Được đưa vào package không chứng minh file đang chạy, nhưng xóa/di chuyển có thể làm hỏng file-list exporter hoặc tài liệu.
- Giữ toàn bộ 13 file test_*.py, 4 UI smoke, benchmark, fake_dynamo và validate_itviec_batch. Unit test có unittest discovery nên không cần có import ở file khác mới là test đang dùng.

## Các quyết định cần chú ý

| File/Folder | Trạng thái | Dependency | Lý do | Mức an toàn xóa |
|---|---|---|---|---|
| `dashboard/moderation_store.py` | F + A | DynamoDB/S3 stores, factory, actions, tests | Phase 1 còn cung cấp khóa/validation/fallback | KEEP |
| `dashboard/s3_moderation_store.py` | F + A | DynamoDB error_code, factory, Phase 2, tests | Compatibility + migration + helper đang dùng | KEEP |
| `dashboard/deploy_moderation_phase2.py` | F + A | Phase 3 import 5 helper/constant; migration tests | Không thể archive riêng nếu không refactor caller | KEEP |
| `dashboard/deploy_moderation_phase3.py` | A | tài liệu Phase 3, test_dynamo_migration, verifier | Migration/provision còn giá trị khôi phục | KEEP |
| `dashboard/activity_store.py` | F | test_activity, test_moderation | SQLite cũ không phải backend UI mặc định, vẫn có coverage compatibility | KEEP |
| `sql/*` | A / F | migration SQL_FILES/ALIASES, verifier; base table/view tham chiếu tên SQL | Không chạy mỗi render nhưng cần dựng/kiểm tra schema | KEEP |
| `collectors/itviec_collector.py` | A + manual | batch collector import collect_job | TEST_LIMIT chỉ dành entrypoint thử nhỏ, module vẫn là dependency pipeline | KEEP |
| `collectors/run_itviec_batches.py` | A / manual | entrypoint main, subprocess discovery/batch/sync | Khác runner EC2, dùng phát triển/debug local | KEEP |
| `dashboard/audit_accounts.py` | A / manual | main → S3Store; hash_valid được main gọi | Kiểm tra integrity không trùng reset/login | KEEP |
| `dashboard/initialize_s3_users.py` | A / manual | main → initialize | Khởi tạo có IfNoneMatch, kiểm tra private bucket; chưa có caller tự động không có nghĩa thừa | KEEP |
| `dashboard/*admin*.ps1`, `reset_admin_password.py`, `bootstrap_admin.py` | A / manual | PowerShell gọi Python; AUTHENTICATION.md, recovery tests | Bootstrap lần đầu khác reset; không bỏ khả năng phục hồi | KEEP |
| `dashboard/renew_aws_session.ps1` | A / manual | aws login; người dùng chạy trực tiếp | Không có caller lưu trong project; giữ công cụ local | KEEP |
| `config/skills.json` | B | Không tìm thấy caller trực tiếp; normalize_skills dùng logic trong code | CẦN KIỂM TRA ý định dùng dictionary; là config, không xóa | REVIEW |
| `config/job_schema.json` | B | Không thấy read/open trực tiếp | Mẫu hợp đồng dữ liệu có giá trị báo cáo; là config | REVIEW |
| `.streamlit/secrets.toml` | A / private | Streamlit/user_storage/moderation_config | Cấu hình local, không in nội dung | KEEP |
| `.streamlit/secrets.toml.phase2.bak`, `.phase3.bak` | F / private | Backup cấu hình trước migration, chưa chứng minh hết nhu cầu restore | Không xóa secrets backup; đã ignore | REVIEW |
| `docs/*FULL_CODE.md`, `docs/*source.zip` | E + F | tài liệu phase, exporter tạo snapshot | Không phải runtime, có giá trị báo cáo/lịch sử; khác source hiện tại | KEEP |
| `data/releases/ec2-source.tar.gz` | D | build_release tạo; provision dùng khi triển khai | Artifact deploy, có thể build lại nhưng còn vai trò phát hành | KEEP |
| `data/tools/**` | D | open_private.ps1 sử dụng Session Manager plugin | Binary/tool tải về cần cho tunnel local, không phải source thừa | KEEP |
| `data/control/ec2_*.sh/json`, `current_release.json` | D + F | remote.py nhận đường dẫn script; state/status/open_private đọc JSON | Lịch sử triển khai/rollback, đường dẫn có IP cũ; chỉ ghi nhận, không chạy/sửa | REVIEW |
| `data/control/*performance*.json/log`, `ui_*.log` | D | benchmark và báo cáo hiệu năng | LIKELY SAFE về runtime nhưng là bằng chứng kiểm thử; vùng dữ liệu bảo vệ | LIKELY SAFE |
| `data/control/*.lock`, `moderation_*_active.json` | D + A | guard/fence backend, mở bằng đường dẫn được dựng | Lock/marker không được đánh giá bằng nội dung trống hay tuổi file | KEEP |
| `data/raw`, `current`, `history`, `clean`, `analytics` | A / dữ liệu | pipeline, processor, dashboard monitoring | Có JSON/Parquet thật; không phân loại là sample chỉ theo tên | KEEP |
| `.venv/**` | D | runtime local, packages + launcher | Đã ignore; có thể dựng lại nhưng xóa sẽ làm môi trường ngừng chạy | KEEP |
| `__pycache__/*.pyc` ngoài `.venv`, `.git`, `data` | C + D | Chỉ bytecode generated; không có script/path load trực tiếp; source .py còn đủ | Được exporter/build_release loại trừ; CPython tái tạo được | SAFE |

Không phát hiện source ứng dụng kiểu app_old/app_backup/*_copy/*_final2/*_bak cần xóa. `_final` trong data/control là script/log xác minh triển khai, không phải bằng chứng tự động về source thừa. Không có page System Status thứ hai hoặc bản tiếng Anh khác đang bỏ navigation.

## Import, constant, helper

SAFE để dọn: import StreamlitSecretNotFoundError trong auth; StorageError trong job_actions; user_store trong personal_pages; time trong market_dashboard và pages/1_System_Status; boto3 và BUCKET trong verify_deployment. Đã kiểm tra AST không được đọc, và tìm toàn source/tests/script/tài liệu không có truy cập thuộc tính/monkeypatch vào những binding này. Chỉ bỏ binding import, không thay chức năng, error handler, identity hay side effect cần thiết; các module phụ thuộc vẫn được import ở đường cần dùng.

Trong System Status, ATHENA_DATABASE/ATHENA_OUTPUT/S3_BUCKET còn từ executor cũ nhưng không được đọc sau khi chuyển sang system_status_data. Chỉ bỏ 3 constant local chết; không sửa config thật, SQL hoặc backend.

Các import khác trong danh sách AST chỉ là ứng viên, giữ lại trong đợt này: migration ModerationError, verifier provision_table, configure_monitoring.ClientError và import trong tests. AST không tự hiểu mọi re-export hoặc side effect. Không xóa helper private: không tìm được ứng viên private chỉ xuất hiện đúng một lần theo kiểm tra thận trọng. Không chứng nhận mọi helper đều reachable bằng phân tích tĩnh.

Các nhóm hàm trùng AST được giữ: current_time ở discover/collector/sync; deleted_ids ở local/S3; __init__/tearDown nhỏ và fake paginator trong tests. Chúng nằm ở các CLI/interface/fixture riêng, gộp lại tạo dependency mới. audit_accounts.hash_valid và passwords.verify_password khác mục đích (kiểm tra cấu trúc so với kiểm tra mật khẩu), không gộp.

## Gitignore

Giữ các rule hiện có cho `.venv`, pycache, secrets, data/user/control/releases/tools/runs. Bổ sung cache test/linter/type-check, .coverage/htmlcov/coverage.xml, logs, test-results và .aws local; mở rộng ignore backup secrets. Không dùng rule rộng *.json/*.zip để tránh che config, dữ liệu và tài liệu báo cáo. Không ignore `data/raw/current/history/clean/analytics` mới trong task này vì cần quyết định quản lý dữ liệu riêng. Ignore không xóa file, cũng không untrack file đã track. Không có `.git` tại root nên chưa thể xác minh tracked/untracked bằng Git.

## Kiểm thử và bảo toàn dữ liệu

Trước cleanup: 95 unit tests PASS (55,957 giây), 4 UI smoke scripts PASS. Kiểm thử migration ghi FakeS3/FakeDynamo và thư mục tạm, không chạy migration thật. Thông báo FAILED của fixture pipeline là tình huống lỗi được test chủ đích, không phải pipeline production thất bại.

Sau cleanup: 95 unit tests PASS (42,678 giây), cả 4 UI smoke PASS; chi tiết tại phần kết quả bên dưới. Không chạy live verify_deployment/verify_dynamo_transactions/verify_moderation_athena vì chúng có thể gọi AWS. Streamlit startup được kiểm tra bằng server local ngắn hạn + health; behavior trang được kiểm tra bằng AppTest/fake clients. Không mở phiên dashboard local sử dụng credential thật để test.

Đã chụp checksum tất cả file trong 6 vùng data bảo vệ và secrets trước sửa. Sau kiểm thử sẽ đối chiếu cả tập đường dẫn lẫn SHA256. Ngoài các cache SAFE, không file nguồn nào được chọn xóa. Không có source archive/migration/test bị chuyển đường dẫn.

## Danh mục chi tiết

Các bảng được tạo từ inventory trước cleanup. A: đang dùng; B: có thể thừa; C: thừa rõ ràng; D: generated/runtime; E: tài liệu; F: legacy. KEEP nghĩa không xóa, không đồng nghĩa mọi file đều chạy production. Không tìm thấy caller tĩnh được ghi rõ thay vì kết luận dead code.

### Số lượng và kích thước trước cleanup

Kiểm kê **14,365 file**, **509,844,818 byte** (486.23 MiB). `.venv`: 13,824 file / 418,569,492 byte. Ngoài `.venv`: 541 file. Phân tích AST 79 file Python, đọc 151 file text (không có lỗi parse/UTF-8). Tập bảo vệ: 317 file. Inventory đo sau khi baseline unit test bắt đầu; cache có thể được tạo thêm nên danh sách SAFE được chốt lại ngay trước cleanup.

| Nhánh | Số file | Byte | Quyết định |
|---|---:|---:|---|
| `.gitignore` | 1 | 186 | Xem bảng phân loại |
| `AUTHENTICATION.md` | 1 | 11,758 | Xem bảng phân loại |
| `requirements.txt` | 1 | 111 | Xem bảng phân loại |
| `.streamlit` | 4 | 2,040 | Xem bảng phân loại |
| `.venv` | 13,824 | 418,569,492 | Không dọn môi trường |
| `collectors` | 7 | 76,349 | Xem bảng phân loại |
| `config` | 5 | 6,102 | Xem bảng phân loại |
| `dashboard` | 98 | 637,915 | Xem bảng phân loại |
| `data` | 326 | 89,262,901 | Xem bảng phân loại |
| `deploy` | 27 | 75,759 | Xem bảng phân loại |
| `docs` | 15 | 822,965 | Xem bảng phân loại |
| `processors` | 3 | 41,362 | Xem bảng phân loại |
| `sql` | 13 | 5,124 | Xem bảng phân loại |
| `tests` | 38 | 328,627 | Xem bảng phân loại |
| `utils` | 2 | 4,127 | Xem bảng phân loại |

### Source, cấu hình, SQL, tests, deploy và tài liệu

| File/Folder | Trạng thái | Dependency | Lý do | Mức an toàn xóa |
|---|---|---|---|---|
| `.gitignore` | A | `deploy/ec2/build_release.py:13`; `utils/export_ec2_source.py:10`; `utils/export_soft_delete_source.py:7` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `.streamlit/secrets.toml` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | Cấu hình riêng/backup phục hồi; không đọc vào báo cáo | KEEP |
| `.streamlit/secrets.toml.example` | A | `AUTHENTICATION.md:29`; `deploy/ec2/build_release.py:12`; `deploy/ec2/install.sh:18` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `.streamlit/secrets.toml.phase2.bak` | F | Không thấy caller trực tiếp; xem loại entrypoint/config | Cấu hình riêng/backup phục hồi; không đọc vào báo cáo | REVIEW |
| `.streamlit/secrets.toml.phase3.bak` | F | Không thấy caller trực tiếp; xem loại entrypoint/config | Cấu hình riêng/backup phục hồi; không đọc vào báo cáo | REVIEW |
| `AUTHENTICATION.md` | A | `deploy/ec2/build_release.py:13`; `docs/EC2_DEPLOYMENT.md:149`; `docs/EC2_PUBLIC_ACCESS.md:49` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `collectors/discover_itviec_jobs.py` | A | `collectors/run_itviec_batches.py:158`; `deploy/ec2/run_pipeline.py:124`; `tests/test_ec2_pipeline.py:53` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `collectors/extract_itviec_job.py` | A | `collectors/itviec_collector.py:10` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `collectors/itviec_batch_collector.py` | A | `collectors/run_itviec_batches.py:508`; `deploy/ec2/run_pipeline.py:134`; `tests/test_ec2_pipeline.py:55` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `collectors/itviec_collector.py` | A | `collectors/itviec_batch_collector.py:10` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `collectors/run_itviec_batches.py` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `config/job_schema.json` | B | Không thấy caller trực tiếp; xem loại entrypoint/config | Không tìm thấy caller; hợp đồng dữ liệu mẫu, giữ lại | REVIEW |
| `config/moderation_dynamodb_iam_policy.json` | A | `deploy/ec2/build_stack.py:12`; `docs/SOFT_DELETE_PHASE3.md:105`; `utils/export_soft_delete_source.py:28` | IAM policy được build_stack đọc; không chạy áp dụng | KEEP |
| `config/moderation_iam_policy.json` | A | `deploy/ec2/build_stack.py:12`; `docs/SOFT_DELETE_PHASE2.md:65`; `utils/export_soft_delete_source.py:20` | IAM policy được build_stack đọc; không chạy áp dụng | KEEP |
| `config/skills.json` | B | Không thấy caller trực tiếp; xem loại entrypoint/config | Không tìm thấy caller; cấu hình mẫu/dictionary, giữ lại | REVIEW |
| `config/user_data_iam_policy.json` | A | `AUTHENTICATION.md:19`; `deploy/ec2/build_stack.py:12` | IAM policy được build_stack đọc; không chạy áp dụng | KEEP |
| `dashboard/activity_store.py` | F | `tests/test_activity.py:9`; `tests/test_moderation.py:122` | SQLite compatibility tests; không dùng mặc định bởi UI | KEEP |
| `dashboard/admin_monitoring.py` | A | `dashboard/app.py:13`; `tests/ui_vietnamese_smoke.py:114`; `data/control/ec2_update_runtime.sh:7` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/app.py` | A | `AUTHENTICATION.md:31`; `dashboard/verify_deployment.py:11`; `data/control/ec2_verify_updated.sh:7` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/athena_admin.py` | A | `dashboard/deploy_moderation_phase2.py:14`; `dashboard/deploy_moderation_phase3.py:14`; `dashboard/verify_moderation_athena.py:5` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/audit_accounts.py` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/auth.py` | A | `dashboard/admin_monitoring.py:7`; `dashboard/app.py:9`; `dashboard/job_actions.py:2` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/aws_clients.py` | A | `dashboard/app.py:44`; `dashboard/dynamo_moderation_store.py:25`; `dashboard/job_data.py:7` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/bootstrap_admin.py` | A | `AUTHENTICATION.md:30`; `dashboard/setup_admin_local.ps1:6` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/deploy_moderation_phase2.py` | A/F | `dashboard/deploy_moderation_phase3.py:15`; `tests/test_s3_moderation.py:129`; `tests/test_s3_moderation.py:144` | Phase 3 còn import helper/constant | KEEP |
| `dashboard/deploy_moderation_phase3.py` | A | `dashboard/verify_dynamo_transactions.py:6`; `tests/test_dynamo_migration.py:16`; `docs/SOFT_DELETE_PHASE3.md:78` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/dynamo_codec.py` | A | `dashboard/deploy_moderation_phase3.py:16`; `dashboard/dynamo_moderation_store.py:7`; `dashboard/verify_dynamo_transactions.py:7` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/dynamo_moderation_store.py` | A | `dashboard/deploy_moderation_phase3.py:17`; `dashboard/moderation_reads.py:21`; `dashboard/moderation_store.py:129` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/initialize_s3_users.py` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/job_actions.py` | A | `dashboard/job_components.py:11`; `dashboard/personal_pages.py:40`; `docs/PERFORMANCE_LOCAL.md:145` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/job_admin_service.py` | A | `dashboard/job_management.py:9`; `tests/test_dynamo_moderation.py:150`; `tests/test_moderation.py:13` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/job_components.py` | A | `dashboard/market_dashboard.py:9`; `docs/PERFORMANCE_LOCAL.md:146`; `docs/UI_VIETNAMESE.md:59` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/job_data.py` | A | `dashboard/admin_monitoring.py:10`; `dashboard/job_admin_service.py:21`; `dashboard/job_management.py:10` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/job_management.py` | A | `dashboard/app.py:11`; `docs/PERFORMANCE_LOCAL.md:148`; `docs/UI_VIETNAMESE.md:60` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/market_dashboard.py` | A | `dashboard/app.py:24`; `dashboard/personal_pages.py:19`; `docs/PERFORMANCE_LOCAL.md:151` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/moderation_config.py` | A | `dashboard/job_data.py:6`; `dashboard/moderation_store.py:126`; `utils/export_soft_delete_source.py:15` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/moderation_projection.py` | A | `dashboard/dynamo_moderation_store.py:215`; `data/control/ec2_install_projection.sh:3`; `deploy/ec2/projection.service:11` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/moderation_reads.py` | A | `dashboard/job_management.py:6`; `dashboard/moderation_store.py:148`; `dashboard/personal_pages.py:10` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/moderation_store.py` | A/F | `dashboard/admin_monitoring.py:11`; `dashboard/deploy_moderation_phase2.py:15`; `dashboard/deploy_moderation_phase3.py:18` | Local gate + validator + factory và legacy tests | KEEP |
| `dashboard/moderation_watch.py` | A | `dashboard/app.py:12`; `docs/PERFORMANCE_LOCAL.md:149`; `utils/export_soft_delete_source.py:12` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/pages/1_System_Status.py` | A | `dashboard/app.py:33`; `docs/PERFORMANCE_LOCAL.md:152`; `docs/UI_VIETNAMESE.md:63` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/passwords.py` | A | `dashboard/auth.py:9`; `dashboard/bootstrap_admin.py:4`; `dashboard/personal_service.py:3` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/personal_pages.py` | A | `dashboard/app.py:10`; `docs/PERFORMANCE_LOCAL.md:147`; `docs/UI_VIETNAMESE.md:58` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/personal_service.py` | A | `dashboard/auth.py:178`; `dashboard/personal_pages.py:6`; `docs/PERFORMANCE_LOCAL.md:145` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/registration.py` | A | `dashboard/auth.py:149`; `tests/ui_vietnamese_smoke.py:16` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/render_context.py` | A | `dashboard/admin_monitoring.py:8`; `dashboard/app.py:4`; `dashboard/auth.py:12` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/renew_aws_session.ps1` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/reset_admin_local.ps1` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/reset_admin_password.py` | A | `tests/test_admin_recovery.py:6`; `AUTHENTICATION.md:72`; `dashboard/reset_admin_local.ps1:4` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/s3_moderation_store.py` | A/F | `dashboard/deploy_moderation_phase2.py:16`; `dashboard/deploy_moderation_phase3.py:19`; `dashboard/dynamo_moderation_store.py:9` | DynamoDB import error_code; migration + S3 compatibility | KEEP |
| `dashboard/s3_store.py` | A | `dashboard/audit_accounts.py:4`; `dashboard/auth.py:10`; `dashboard/bootstrap_admin.py:5` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/setup_admin_local.ps1` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/sync_moderation_projection.py` | A | `data/control/ec2_install_projection.sh:3`; `deploy/ec2/projection.service:11` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/system_status_data.py` | A | `dashboard/pages/1_System_Status.py:10`; `docs/PERFORMANCE_LOCAL.md:163` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/ui_labels.py` | A | `dashboard/admin_monitoring.py:9`; `dashboard/auth.py:11`; `dashboard/job_components.py:10` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/user_storage.py` | A | `dashboard/auth.py:28`; `dashboard/job_actions.py:3`; `dashboard/job_components.py:7` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/verify_deployment.py` | A | `data/control/ec2_deploy_current.sh:39`; `deploy/ec2/activate_pipeline.sh:9`; `deploy/ec2/verify_remote.sh:13` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/verify_dynamo_transactions.py` | A | `docs/SOFT_DELETE_PHASE3.md:114,119`; `utils/export_soft_delete_source.py:23` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `dashboard/verify_moderation_athena.py` | A | `docs/SOFT_DELETE_PHASE2.md:80,85`; `utils/export_soft_delete_source.py:17` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `deploy/ec2/activate_pipeline.sh` | A | `docs/EC2_DEPLOYMENT.md:23` | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/build_release.py` | A | `docs/EC2_DEPLOYMENT.md:66` | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/build_stack.py` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/configure_monitoring.py` | A | `docs/EC2_DEPLOYMENT.md:151` | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/configure_public_https.sh` | A | `data/control/ec2_deployment.json:27`; `docs/EC2_PUBLIC_ACCESS.md:42` | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/enable_public.py` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/install.sh` | A | `deploy/ec2/build_stack.py:76`; `deploy/ec2/stack.json:338`; `docs/EC2_DEPLOYMENT.md:69,75` | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/install_monitoring.sh` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/nginx.conf` | A | `deploy/ec2/install.sh:45` | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/open_private.ps1` | A | `docs/EC2_DEPLOYMENT.md:17` | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/pipeline.service` | A | `data/control/ec2_exit_reporting.sh:4,6`; `data/control/ec2_final_verification.json:3`; `data/control/ec2_install_projection.sh:9` | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/pipeline.timer` | A | `data/control/ec2_final_verification.json:3`; `data/control/ec2_final_verification.sh:27,28`; `data/control/ec2_verify_updated.sh:3,4` | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/projection.service` | A | `data/control/ec2_https_current.sh:80`; `data/control/ec2_install_projection.sh:4,9`; `deploy/ec2/configure_public_https.sh:80` | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/projection.timer` | A | `data/control/ec2_final_verification.sh:27`; `data/control/ec2_install_projection.sh:5,8`; `data/control/ec2_verify_updated.sh:3,4` | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/provision.py` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/proxy.inc` | A | `data/control/ec2_https_current.sh:42`; `deploy/ec2/configure_public_https.sh:42`; `deploy/ec2/install.sh:47` | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/public-stack.json` | D/A | `deploy/ec2/enable_public.py:24` | Generated CloudFormation nhưng provision/enable_public đọc; không xóa | KEEP |
| `deploy/ec2/remote.py` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/repair_bootstrap.sh` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/report_pipeline_exit.py` | A | `data/control/ec2_exit_reporting.sh:3`; `deploy/ec2/pipeline.service:13` | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/run_pipeline.py` | A | `data/control/ec2_update_runtime.sh:7`; `deploy/ec2/pipeline.service:12`; `tests/test_ec2_pipeline.py:9` | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/runtime.env.example` | A | `deploy/ec2/install.sh:36` | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/stack.json` | D/A | `deploy/ec2/build_stack.py:82`; `deploy/ec2/enable_public.py:24`; `deploy/ec2/provision.py:3,62` | Generated CloudFormation nhưng provision/enable_public đọc; không xóa | KEEP |
| `deploy/ec2/status.py` | A | `AUTHENTICATION.md:117`; `docs/EC2_DEPLOYMENT.md:25` | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/streamlit.service` | A | `deploy/ec2/install.sh:38` | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `deploy/ec2/verify_remote.sh` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | Entrypoint CLI hoặc config systemd/deploy, giữ vận hành/rollback; không chạy | KEEP |
| `docs/EC2_DEPLOYMENT.md` | E | `AUTHENTICATION.md:117`; `deploy/ec2/build_release.py:13`; `utils/export_ec2_source.py:11` | Báo cáo/snapshot bàn giao, giữ bằng chứng; không phải source runtime | KEEP |
| `docs/EC2_PUBLIC_ACCESS.md` | E | `AUTHENTICATION.md:115`; `deploy/ec2/build_release.py:14`; `docs/EC2_DEPLOYMENT.md:6` | Báo cáo/snapshot bàn giao, giữ bằng chứng; không phải source runtime | KEEP |
| `docs/PERFORMANCE_LOCAL.md` | E | `AUTHENTICATION.md:127`; `docs/EC2_DEPLOYMENT.md:170` | Báo cáo/snapshot bàn giao, giữ bằng chứng; không phải source runtime | KEEP |
| `docs/SOFT_DELETE.md` | E | `utils/export_soft_delete_source.py:41` | Báo cáo/snapshot bàn giao, giữ bằng chứng; không phải source runtime | KEEP |
| `docs/SOFT_DELETE_FULL_CODE.md` | E | Không thấy caller trực tiếp; xem loại entrypoint/config | Báo cáo/snapshot bàn giao, giữ bằng chứng; không phải source runtime | KEEP |
| `docs/SOFT_DELETE_PHASE2.md` | E | `AUTHENTICATION.md:105`; `docs/SOFT_DELETE.md:3`; `utils/export_soft_delete_source.py:41` | Báo cáo/snapshot bàn giao, giữ bằng chứng; không phải source runtime | KEEP |
| `docs/SOFT_DELETE_PHASE2_FULL_CODE.md` | E | Không thấy caller trực tiếp; xem loại entrypoint/config | Báo cáo/snapshot bàn giao, giữ bằng chứng; không phải source runtime | KEEP |
| `docs/SOFT_DELETE_PHASE3.md` | E | `AUTHENTICATION.md:101,110`; `deploy/ec2/build_release.py:15`; `docs/SOFT_DELETE_PHASE2.md:3` | Báo cáo/snapshot bàn giao, giữ bằng chứng; không phải source runtime | KEEP |
| `docs/SOFT_DELETE_PHASE3_FULL_CODE.md` | E | `utils/export_soft_delete_source.py:32` | Báo cáo/snapshot bàn giao, giữ bằng chứng; không phải source runtime | KEEP |
| `docs/UI_VIETNAMESE.md` | E | `AUTHENTICATION.md:122` | Báo cáo/snapshot bàn giao, giữ bằng chứng; không phải source runtime | KEEP |
| `docs/ec2_deployment_source.zip` | E | `utils/export_ec2_source.py:15` | Báo cáo/snapshot bàn giao, giữ bằng chứng; không phải source runtime | KEEP |
| `docs/performance_results.json` | E | `AUTHENTICATION.md:127`; `docs/PERFORMANCE_LOCAL.md:63,168` | Báo cáo/snapshot bàn giao, giữ bằng chứng; không phải source runtime | KEEP |
| `docs/soft_delete_phase1_source.zip` | E | Không thấy caller trực tiếp; xem loại entrypoint/config | Báo cáo/snapshot bàn giao, giữ bằng chứng; không phải source runtime | KEEP |
| `docs/soft_delete_phase2_source.zip` | E | Không thấy caller trực tiếp; xem loại entrypoint/config | Báo cáo/snapshot bàn giao, giữ bằng chứng; không phải source runtime | KEEP |
| `docs/soft_delete_phase3_source.zip` | E | `utils/export_soft_delete_source.py:39` | Báo cáo/snapshot bàn giao, giữ bằng chứng; không phải source runtime | KEEP |
| `processors/clean_itviec.py` | A | `data/control/ec2_seed_and_smoke.sh:18`; `deploy/ec2/run_pipeline.py:155` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `processors/export_itviec_parquet.py` | A | `data/control/ec2_seed_and_smoke.sh:19`; `deploy/ec2/run_pipeline.py:161` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `processors/sync_itviec_current.py` | A | `collectors/run_itviec_batches.py:531`; `deploy/ec2/run_pipeline.py:146` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `requirements.txt` | A | `AUTHENTICATION.md:28`; `data/control/ec2_deploy_current.sh:18`; `deploy/ec2/build_release.py:12` | Runtime/manual/dependency cần giữ; không kết luận chỉ từ import | KEEP |
| `sql/alias_itviec_active_job_skills_v3.sql` | A | `dashboard/deploy_moderation_phase3.py:33`; `utils/export_soft_delete_source.py:28` | DDL/view/migration và đối chiếu schema; không chạy trong task | KEEP |
| `sql/alias_itviec_active_jobs_v3.sql` | A | `dashboard/deploy_moderation_phase3.py:32`; `utils/export_soft_delete_source.py:27` | DDL/view/migration và đối chiếu schema; không chạy trong task | KEEP |
| `sql/alias_itviec_deleted_jobs_v3.sql` | A | `dashboard/deploy_moderation_phase3.py:31`; `utils/export_soft_delete_source.py:27` | DDL/view/migration và đối chiếu schema; không chạy trong task | KEEP |
| `sql/create_itviec_active_jobs_v3_view.sql` | A | `dashboard/deploy_moderation_phase3.py:27`; `utils/export_soft_delete_source.py:26` | DDL/view/migration và đối chiếu schema; không chạy trong task | KEEP |
| `sql/create_itviec_active_jobs_view.sql` | A | `dashboard/deploy_moderation_phase2.py:24`; `dashboard/deploy_moderation_phase3.py:32`; `utils/export_soft_delete_source.py:19` | DDL/view/migration và đối chiếu schema; không chạy trong task | KEEP |
| `sql/create_itviec_active_skills_v3_view.sql` | A | `dashboard/deploy_moderation_phase3.py:28`; `utils/export_soft_delete_source.py:26` | DDL/view/migration và đối chiếu schema; không chạy trong task | KEEP |
| `sql/create_itviec_active_skills_view.sql` | A | `dashboard/deploy_moderation_phase2.py:25`; `dashboard/deploy_moderation_phase3.py:33`; `utils/export_soft_delete_source.py:19` | DDL/view/migration và đối chiếu schema; không chạy trong task | KEEP |
| `sql/create_itviec_deleted_jobs_v3_view.sql` | A | `dashboard/deploy_moderation_phase3.py:26`; `utils/export_soft_delete_source.py:25` | DDL/view/migration và đối chiếu schema; không chạy trong task | KEEP |
| `sql/create_itviec_deleted_jobs_view.sql` | A | `dashboard/deploy_moderation_phase2.py:23`; `dashboard/deploy_moderation_phase3.py:31`; `utils/export_soft_delete_source.py:18` | DDL/view/migration và đối chiếu schema; không chạy trong task | KEEP |
| `sql/create_itviec_moderation_table.sql` | A | `dashboard/deploy_moderation_phase2.py:22`; `dashboard/verify_moderation_athena.py:38`; `utils/export_soft_delete_source.py:18` | DDL/view/migration và đối chiếu schema; không chạy trong task | KEEP |
| `sql/create_itviec_moderation_v3_table.sql` | A | `dashboard/deploy_moderation_phase3.py:25`; `utils/export_soft_delete_source.py:25` | DDL/view/migration và đối chiếu schema; không chạy trong task | KEEP |
| `sql/create_itviec_skills_view.sql` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | DDL/view/migration và đối chiếu schema; không chạy trong task | KEEP |
| `sql/create_itviec_table.sql` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | DDL/view/migration và đối chiếu schema; không chạy trong task | KEEP |
| `tests/benchmark_pages.py` | A | `docs/PERFORMANCE_LOCAL.md:32,164` | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `tests/fake_dynamo.py` | A | `tests/benchmark_pages.py:23`; `tests/test_dynamo_migration.py:11`; `tests/test_dynamo_migration.py:97` | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `tests/test_activity.py` | A | `utils/export_soft_delete_source.py:17` | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `tests/test_admin_recovery.py` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `tests/test_auth.py` | A | `tests/test_activity.py:11`; `tests/test_moderation.py:12`; `tests/test_performance_safety.py:15` | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `tests/test_dynamo_migration.py` | A | `utils/export_soft_delete_source.py:24` | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `tests/test_dynamo_moderation.py` | A | `tests/benchmark_pages.py:22`; `tests/test_dynamo_migration.py:12`; `tests/ui_performance_safety.py:6` | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `tests/test_ec2_pipeline.py` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `tests/test_moderation.py` | A | `utils/export_soft_delete_source.py:13` | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `tests/test_performance_safety.py` | A | `docs/PERFORMANCE_LOCAL.md:165` | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `tests/test_registration.py` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `tests/test_s3_auth.py` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `tests/test_s3_moderation.py` | A | `tests/test_dynamo_moderation.py:16`; `utils/export_soft_delete_source.py:17` | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `tests/test_s3_store.py` | A | `tests/test_admin_recovery.py:8`; `tests/test_dynamo_moderation.py:17`; `tests/test_performance_safety.py:14` | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `tests/test_ui_labels.py` | A | `docs/UI_VIETNAMESE.md:72` | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `tests/ui_moderation_smoke.py` | A | `docs/PERFORMANCE_LOCAL.md:155,177`; `docs/SOFT_DELETE.md:77`; `docs/SOFT_DELETE_PHASE2.md:78` | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `tests/ui_performance_safety.py` | A | `docs/PERFORMANCE_LOCAL.md:166,179` | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `tests/ui_registration_smoke.py` | A | `docs/PERFORMANCE_LOCAL.md:176`; `docs/SOFT_DELETE_PHASE3.md:112`; `docs/UI_VIETNAMESE.md:65,89` | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `tests/ui_vietnamese_smoke.py` | A | `docs/PERFORMANCE_LOCAL.md:155,178`; `docs/UI_VIETNAMESE.md:73,91` | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `tests/validate_itviec_batch.py` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | Test discovery/UI/manual validation/fixture; giữ coverage | KEEP |
| `utils/export_ec2_source.py` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | CLI export snapshot dùng danh sách/duyệt source, giữ phục vụ bàn giao | KEEP |
| `utils/export_soft_delete_source.py` | A | Không thấy caller trực tiếp; xem loại entrypoint/config | CLI export snapshot dùng danh sách/duyệt source, giữ phục vụ bàn giao | KEEP |

### So sánh ZIP lịch sử (không sửa archive)

| File | Entry | Khớp source | Khác source | Không có local | Xử lý |
|---|---:|---:|---:|---:|---|
| `docs/ec2_deployment_source.zip` | 113 | 90 | 23 | 0 | KEEP: snapshot lịch sử, không phải bản current |
| `docs/soft_delete_phase1_source.zip` | 19 | 1 | 18 | 0 | KEEP: snapshot lịch sử, không phải bản current |
| `docs/soft_delete_phase2_source.zip` | 33 | 11 | 22 | 0 | KEEP: snapshot lịch sử, không phải bản current |
| `docs/soft_delete_phase3_source.zip` | 50 | 33 | 17 | 0 | KEEP: snapshot lịch sử, không phải bản current |

Có thể đề xuất docs/archive cho snapshot phase cũ ở task sau, nhưng chưa chuyển vì exporter/file-list/tài liệu vẫn dùng đường dẫn hiện tại. Không coi snapshot ZIP là bản deploy mới nhất.

### SAFE: danh sách bytecode chốt trước khi dọn

76 file, 696,172 byte. Tất cả có source tương ứng; không có module chỉ tồn tại dưới dạng pyc. Backup để restore nếu test fail nằm ngoài project: `C:\Users\ASUS\AppData\Local\Temp\vnjob-cleanup-20261031-local-backup.zip`. Chỉ chọn file trong các __pycache__ đã liệt kê; không xóa cache của .venv hoặc data.

| File/Folder | Trạng thái | Dependency | Lý do | Mức an toàn xóa |
|---|---|---|---|---|
| `dashboard/__pycache__/activity_store.cpython-312.pyc` | C/D | Source `dashboard/activity_store.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/activity_store.cpython-314.pyc` | C/D | Source `dashboard/activity_store.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/admin_monitoring.cpython-314.pyc` | C/D | Source `dashboard/admin_monitoring.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/athena_admin.cpython-312.pyc` | C/D | Source `dashboard/athena_admin.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/athena_admin.cpython-314.pyc` | C/D | Source `dashboard/athena_admin.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/auth.cpython-312.pyc` | C/D | Source `dashboard/auth.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/auth.cpython-314.pyc` | C/D | Source `dashboard/auth.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/aws_clients.cpython-312.pyc` | C/D | Source `dashboard/aws_clients.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/aws_clients.cpython-314.pyc` | C/D | Source `dashboard/aws_clients.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/deploy_moderation_phase2.cpython-312.pyc` | C/D | Source `dashboard/deploy_moderation_phase2.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/deploy_moderation_phase2.cpython-314.pyc` | C/D | Source `dashboard/deploy_moderation_phase2.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/deploy_moderation_phase3.cpython-312.pyc` | C/D | Source `dashboard/deploy_moderation_phase3.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/deploy_moderation_phase3.cpython-314.pyc` | C/D | Source `dashboard/deploy_moderation_phase3.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/dynamo_codec.cpython-312.pyc` | C/D | Source `dashboard/dynamo_codec.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/dynamo_codec.cpython-314.pyc` | C/D | Source `dashboard/dynamo_codec.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/dynamo_moderation_store.cpython-312.pyc` | C/D | Source `dashboard/dynamo_moderation_store.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/dynamo_moderation_store.cpython-314.pyc` | C/D | Source `dashboard/dynamo_moderation_store.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/job_actions.cpython-312.pyc` | C/D | Source `dashboard/job_actions.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/job_actions.cpython-314.pyc` | C/D | Source `dashboard/job_actions.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/job_admin_service.cpython-312.pyc` | C/D | Source `dashboard/job_admin_service.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/job_admin_service.cpython-314.pyc` | C/D | Source `dashboard/job_admin_service.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/job_components.cpython-312.pyc` | C/D | Source `dashboard/job_components.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/job_components.cpython-314.pyc` | C/D | Source `dashboard/job_components.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/job_data.cpython-314.pyc` | C/D | Source `dashboard/job_data.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/job_management.cpython-314.pyc` | C/D | Source `dashboard/job_management.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/market_dashboard.cpython-314.pyc` | C/D | Source `dashboard/market_dashboard.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/moderation_config.cpython-312.pyc` | C/D | Source `dashboard/moderation_config.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/moderation_config.cpython-314.pyc` | C/D | Source `dashboard/moderation_config.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/moderation_projection.cpython-312.pyc` | C/D | Source `dashboard/moderation_projection.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/moderation_projection.cpython-314.pyc` | C/D | Source `dashboard/moderation_projection.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/moderation_reads.cpython-312.pyc` | C/D | Source `dashboard/moderation_reads.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/moderation_reads.cpython-314.pyc` | C/D | Source `dashboard/moderation_reads.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/moderation_store.cpython-312.pyc` | C/D | Source `dashboard/moderation_store.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/moderation_store.cpython-314.pyc` | C/D | Source `dashboard/moderation_store.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/moderation_watch.cpython-314.pyc` | C/D | Source `dashboard/moderation_watch.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/passwords.cpython-312.pyc` | C/D | Source `dashboard/passwords.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/passwords.cpython-314.pyc` | C/D | Source `dashboard/passwords.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/personal_pages.cpython-314.pyc` | C/D | Source `dashboard/personal_pages.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/personal_service.cpython-312.pyc` | C/D | Source `dashboard/personal_service.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/personal_service.cpython-314.pyc` | C/D | Source `dashboard/personal_service.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/registration.cpython-312.pyc` | C/D | Source `dashboard/registration.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/registration.cpython-314.pyc` | C/D | Source `dashboard/registration.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/render_context.cpython-312.pyc` | C/D | Source `dashboard/render_context.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/render_context.cpython-314.pyc` | C/D | Source `dashboard/render_context.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/reset_admin_password.cpython-312.pyc` | C/D | Source `dashboard/reset_admin_password.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/s3_moderation_store.cpython-312.pyc` | C/D | Source `dashboard/s3_moderation_store.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/s3_moderation_store.cpython-314.pyc` | C/D | Source `dashboard/s3_moderation_store.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/s3_store.cpython-312.pyc` | C/D | Source `dashboard/s3_store.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/s3_store.cpython-314.pyc` | C/D | Source `dashboard/s3_store.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/system_status_data.cpython-314.pyc` | C/D | Source `dashboard/system_status_data.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/ui_labels.cpython-312.pyc` | C/D | Source `dashboard/ui_labels.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/ui_labels.cpython-314.pyc` | C/D | Source `dashboard/ui_labels.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/user_storage.cpython-312.pyc` | C/D | Source `dashboard/user_storage.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/__pycache__/user_storage.cpython-314.pyc` | C/D | Source `dashboard/user_storage.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `dashboard/pages/__pycache__/1_System_Status.cpython-314.pyc` | C/D | Source `dashboard/pages/1_System_Status.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `collectors/__pycache__/extract_itviec_job.cpython-314.pyc` | C/D | Source `collectors/extract_itviec_job.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `collectors/__pycache__/itviec_collector.cpython-314.pyc` | C/D | Source `collectors/itviec_collector.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `deploy/ec2/__pycache__/run_pipeline.cpython-312.pyc` | C/D | Source `deploy/ec2/run_pipeline.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `tests/__pycache__/fake_dynamo.cpython-312.pyc` | C/D | Source `tests/fake_dynamo.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `tests/__pycache__/fake_dynamo.cpython-314.pyc` | C/D | Source `tests/fake_dynamo.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `tests/__pycache__/test_activity.cpython-312.pyc` | C/D | Source `tests/test_activity.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `tests/__pycache__/test_admin_recovery.cpython-312.pyc` | C/D | Source `tests/test_admin_recovery.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `tests/__pycache__/test_auth.cpython-312.pyc` | C/D | Source `tests/test_auth.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `tests/__pycache__/test_dynamo_migration.cpython-312.pyc` | C/D | Source `tests/test_dynamo_migration.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `tests/__pycache__/test_dynamo_moderation.cpython-312.pyc` | C/D | Source `tests/test_dynamo_moderation.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `tests/__pycache__/test_dynamo_moderation.cpython-314.pyc` | C/D | Source `tests/test_dynamo_moderation.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `tests/__pycache__/test_ec2_pipeline.cpython-312.pyc` | C/D | Source `tests/test_ec2_pipeline.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `tests/__pycache__/test_moderation.cpython-312.pyc` | C/D | Source `tests/test_moderation.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `tests/__pycache__/test_performance_safety.cpython-312.pyc` | C/D | Source `tests/test_performance_safety.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `tests/__pycache__/test_registration.cpython-312.pyc` | C/D | Source `tests/test_registration.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `tests/__pycache__/test_s3_auth.cpython-312.pyc` | C/D | Source `tests/test_s3_auth.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `tests/__pycache__/test_s3_moderation.cpython-312.pyc` | C/D | Source `tests/test_s3_moderation.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `tests/__pycache__/test_s3_moderation.cpython-314.pyc` | C/D | Source `tests/test_s3_moderation.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `tests/__pycache__/test_s3_store.cpython-312.pyc` | C/D | Source `tests/test_s3_store.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `tests/__pycache__/test_s3_store.cpython-314.pyc` | C/D | Source `tests/test_s3_store.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |
| `tests/__pycache__/test_ui_labels.cpython-312.pyc` | C/D | Source `tests/test_ui_labels.py` | CPython generated, không explicit load; build/export loại trừ | SAFE |

### Runtime/control được giữ nguyên

| File/Folder | Trạng thái | Dependency | Lý do | Mức an toàn xóa |
|---|---|---|---|---|
| `data/control/current_release.json` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | REVIEW |
| `data/control/dynamo_moderation_gate.lock` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | KEEP |
| `data/control/ec2_deployment.json` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | REVIEW |
| `data/control/ec2_deploy_current.sh` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | REVIEW |
| `data/control/ec2_exit_reporting.sh` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | REVIEW |
| `data/control/ec2_final_verification.json` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | REVIEW |
| `data/control/ec2_final_verification.sh` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | REVIEW |
| `data/control/ec2_https_current.sh` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | REVIEW |
| `data/control/ec2_install_projection.sh` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | REVIEW |
| `data/control/ec2_seed_and_smoke.sh` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | REVIEW |
| `data/control/ec2_seed_check.json` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | REVIEW |
| `data/control/ec2_sync_final_source.sh` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | REVIEW |
| `data/control/ec2_tunnel.log` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |
| `data/control/ec2_tunnel_error.log` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |
| `data/control/ec2_tunnel_parameters.json` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | REVIEW |
| `data/control/ec2_update_runtime.sh` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | REVIEW |
| `data/control/ec2_verify_certificate_renewal.sh` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | REVIEW |
| `data/control/ec2_verify_updated.sh` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | REVIEW |
| `data/control/job_moderation.lock` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | KEEP |
| `data/control/moderation_dynamodb_active.json` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | KEEP |
| `data/control/moderation_s3_active.json` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | KEEP |
| `data/control/performance_after.json` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |
| `data/control/performance_after.log` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |
| `data/control/performance_before.json` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |
| `data/control/performance_before.log` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |
| `data/control/ui_moderation_local.log` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |
| `data/control/ui_moderation_smoke_final.log` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |
| `data/control/ui_moderation_smoke_optimized_final.log` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |
| `data/control/ui_moderation_smoke_performance.log` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |
| `data/control/ui_performance_safety_final.log` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |
| `data/control/ui_performance_safety_optimized_final.log` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |
| `data/control/ui_performance_safety_performance.log` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |
| `data/control/ui_registration_smoke_final.log` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |
| `data/control/ui_registration_smoke_optimized_final.log` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |
| `data/control/ui_registration_smoke_performance.log` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |
| `data/control/ui_vietnamese_local.log` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |
| `data/control/ui_vietnamese_smoke_final.log` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |
| `data/control/ui_vietnamese_smoke_optimized_final.log` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |
| `data/control/ui_vietnamese_smoke_performance.log` | D | Runtime/benchmark/deployment state, caller có thể qua CLI/đường dẫn dựng | Vùng data bảo vệ; giữ nguyên dù là log cũ | LIKELY SAFE |

## Kết quả thực hiện sau báo cáo

1. **Tổng rà soát:** 14.365 file metadata lúc inventory, gồm 13.824 file trong .venv và 541 file ngoài .venv; phân tích AST 79 file Python và đọc 151 file text. Không coi việc kiểm kê thư viện bên thứ ba là review code của chúng. Bảng chi tiết và inventory JSON cho phép tra lại dependency.
2. **Đang dùng:** giữ dashboard/navigation/auth/user storage, pipeline, projection, migration/verification, deploy/config, SQL và tests. Không có source nào bị xóa.
3. **Thừa rõ ràng:** đã xóa 76 bytecode .pyc ngoài .venv/data (696.172 byte, khoảng 679,86 KiB) đúng manifest SAFE sau khi kiểm tra path/SHA256. Mọi file đều có source .py. Đã xóa các __pycache__ trở thành trống; không recursive-delete source.
4. **Cần review:** config/skills.json, config/job_schema.json, secrets.toml.phase2.bak/phase3.bak; log/benchmark/control scripts lịch sử. Không xóa hoặc archive các mục này.
5. **Legacy:** giữ SQLite ActivityStore, local/S3 moderation, Phase 2 migration/SQL và toàn bộ tài liệu phase. Lý do cụ thể ở bảng, không chỉ vì tuổi file.
6. **Generated/runtime:** .venv, bytecode, release tar, tools SSM, control state/log, ZIP/full-code snapshot. Không đồng nhất generated với có thể xóa: stack.json và public-stack.json vẫn là input deploy; marker/lock vẫn là dependency guard.
7. **Gitignore đã bổ sung:** *.pyo, .pytest_cache/, .mypy_cache/, .ruff_cache/, .coverage, .coverage.*, coverage.xml, htmlcov/, test-results/, logs/, *.log, .streamlit/cache/, .aws/, .streamlit/secrets.toml.*.bak. Không xóa file secret, không sửa dữ liệu, không chỉnh Git index.
8. **File đã xóa:** chỉ 76 cache SAFE ở bảng trên. 0 source, 0 test, 0 migration, 0 tài liệu, 0 config, 0 file dữ liệu được cleanup xóa. Hai cache collector được tiến trình đang chạy tự tạo lại; không xóa đuổi theo tiến trình.
9. **Không xóa vì an toàn:** tất cả KEEP/REVIEW/LIKELY SAFE. Chưa chuyển docs/archive để không hỏng exporter, link tài liệu hoặc đường dẫn phục hồi.
10. **Import/constant/helper:** bỏ 7 import và 3 constant không đọc trong 6 file Python; không xóa hàm/class/helper. Danh sách file sửa: dashboard/auth.py, job_actions.py, personal_pages.py, market_dashboard.py, pages/1_System_Status.py, verify_deployment.py và .gitignore. AST của mọi function/class trong 6 file so với backup trước cleanup giống nhau (bỏ qua vị trí dòng).
11. **Dung lượng:** gross cache xóa 696.172 byte; số đo whole-project ở cuối chỉ là snapshot vì collector đang ghi dữ liệu và báo cáo được thêm. Không tuyên bố toàn project giảm đúng 696 KiB. .venv (~399 MiB) và dữ liệu vẫn giữ.
12. **Tests trước/sau:** 95/95 unit tests PASS ở cả hai mốc; 4/4 UI scripts PASS ở cả hai mốc. Sau sửa còn có syntax 79/79, offline import 25/25 và Streamlit server loopback health 200 ok, server kiểm tra đã đóng. Các script UI kiểm tra đăng ký/USER/ADMIN/login/profile/pending save-apply, public dashboard, System Status/Crawl/Data Quality, Job Management, delete/restore/audit; unit + UI fake AWS kiểm tra Athena timeout/cancel, S3 CAS, DynamoDB transaction/migration/revision. Không kiểm thử các tài nguyên AWS thật. Thời gian suite không dùng làm benchmark hiệu năng.
13. **Bảo toàn dữ liệu:** không có đường dẫn baseline bảo vệ bị mất. Tuy nhiên không thể khẳng định mọi dữ liệu bất biến trong suốt task: có runner local chạy đồng thời và cập nhật dữ liệu hợp lệ bên ngoài cleanup; chi tiết snapshot checksum bên dưới. Task này không chạy/dừng collector hoặc sửa dữ liệu/secret.
14. **Schema/backend:** không sửa SQL, JSON config, schema, API nghiệp vụ, thuật toán/hash mật khẩu, ETag, transaction, role check, UI flow, pipeline hoặc moderation semantics. Chỉ import/constant không dùng và ignore/cache được dọn; kiểm thử hồi quy PASS. Không chứng nhận toàn bộ production bằng test local.
15. **Deployment:** không AWS API/CLI, SSH/SSM, EC2 deploy/restart, Nginx/HTTPS/IAM/CloudFormation, migration hoặc upload source nào được thực hiện. Không thay đổi trạng thái EC2 hiện có.

### Bảo toàn dữ liệu và tiến trình đồng thời

Trong khi audit, kiểm tra process local thấy collectors/run_itviec_batches.py (PID 812/21316) và collectors/itviec_batch_collector.py (PID 9548/20664). Đây là process đã có sẵn ngoài task; cleanup không khởi động hoặc dừng chúng. Điều này còn là bằng chứng runner manual vẫn đang được dùng và cần KEEP. Không xóa/restore đè current để ép checksum khớp baseline.

Snapshot kiểm tra lúc `2026-10-31T02:34:29.244919+00:00` (UTC): 317 file baseline bảo vệ, 316 file giữ nguyên SHA256; không mất file baseline.

- Đổi nội dung trong khi collector hoạt động: `data/current/itviec/current_jobs.json`.
- File dữ liệu mới xuất hiện: `data/history/itviec/events_20261031_093428.json`, `data/raw/itviec/batches/itviec_batch_001_20261031_023427.json`, `data/raw/itviec/batches/itviec_batch_006_20261031_022817.json`.
- Bytecode được tạo lại: `collectors/__pycache__/extract_itviec_job.cpython-314.pyc`, `collectors/__pycache__/itviec_collector.cpython-314.pyc`.

Không có thay đổi SHA256 ở secrets hoặc data/control trong snapshot này. Bộ kiểm tra ban đầu kỳ vọng tập dữ liệu đứng yên đã phát hiện các file mới, sau đó ghi nhận riêng hoạt động đồng thời thay vì bỏ qua chênh lệch. Không thể đưa ra cam kết dữ liệu tổng thể không thay đổi khi collector tiếp tục ghi.

### Lưu ý để review sau (chưa sửa behavior)

- deploy/ec2/configure_public_https.sh chứa IP cũ cố định; deploy/ec2/verify_remote.sh vẫn kiểm tra cấu hình private HTTP 403. Đây là công cụ theo giai đoạn, không nên chạy mù trên máy public hiện tại. Giữ vì giá trị lịch sử/bootstrap, chỉ cân nhắc tham số hóa trong task vận hành riêng.
- dashboard/renew_aws_session.ps1 còn thông báo tên nút cũ. Ghi nhận để sửa câu chữ sau, không xóa công cụ đăng nhập AWS.
- Những ZIP/FULL_CODE và báo cáo giai đoạn phản ánh thời điểm xuất, không phải trạng thái production mới nhất. Không regen hoặc di chuyển trong cleanup vì cần giữ lịch sử.
- Không thêm chức năng mới, không gộp helper thời gian, không refactor các lớp compatibility chỉ để giảm vài dòng.

### Bản sao phục hồi và bằng chứng

Backup cache + 7 file trước sửa nằm tại `C:\Users\ASUS\AppData\Local\Temp\vnjob-cleanup-20261031-local-backup.zip` (ngoài source, không chứa secrets/data). Không có test fail nên không cần restore. Các kết quả máy đọc nằm trong `docs/cleanup_validation.json`; inventory/dependency ở `docs/cleanup_audit.json`.

Whole-tree snapshot sau cleanup: **14,297 file / 510,319,197 byte** (486.68 MiB); trước: **14,365 / 509,844,818 byte** (486.23 MiB). Chênh lệch bao gồm dữ liệu mới + 3 báo cáo audit và bytecode được tạo lại; không dùng để kết luận mức tiết kiệm thuần. Kích thước báo cáo thay đổi nhẹ sau khi ghi dòng kết quả này.

**CHỈ DỌN SOURCE LOCAL. KHÔNG XÓA DỮ LIỆU AWS. KHÔNG DEPLOY EC2.**
