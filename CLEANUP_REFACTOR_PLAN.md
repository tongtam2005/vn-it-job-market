# Kế hoạch cleanup và chuẩn hóa cấu trúc local

Ngày 31/10/2026. Project: `E:\vn-it-job-market`. Kế hoạch được lập trước khi xóa/rename/move.

## Phạm vi và bằng chứng

Chỉ sửa local. Không AWS API/CLI, EC2/SSM/SSH, service production, deploy, IAM, SQL migration hay tài nguyên AWS. Không đổi schema/enum/S3 key/table/view/service. Giữ `.venv`, dữ liệu tuyển dụng, accounts, audit và marker/lock. Không refactor sang nhiều package mới vì lợi ích không tương xứng rủi ro.

Đã đối chiếu inventory/dependency của CLEANUP_ANALYSIS.md, tìm lại import/path/subprocess/PowerShell/shell/systemd/SQL/tests/docs/exporter và kiểm kê metadata mới. Baseline: 14.372 file / 2.769 thư mục / 521.024.351 byte; .venv chiếm 13.824 file. Hash bảo vệ 372 file trong vùng dữ liệu + Streamlit secrets. Các con số là snapshot: collector local có thể đang ghi thêm dữ liệu.

Unit tests trước sửa: 95 PASS, 42,773 giây. File dữ liệu/secret không được copy vào backup; chỉ ghi SHA256. Backup source, artifact được dọn và snapshot lịch sử phục vụ rollback nằm ngoài project trong `%TEMP%/vnjob-refactor-20261031/rollback.zip`.

## Bảng hành động

| Current Path | Action | New Path | Reason | Risk |
|---|---|---|---|---|
| dashboard/pages/1_System_Status.py | RENAME | dashboard/pages/system_status.py | st.Page/st.navigation đã định thứ tự; không cần số/viết hoa. Giữ title, vị trí, explicit url_path=System_Status để giữ URL cũ | LOW, cần test navigation/import |
| docs/ec2_deployment_source.zip | ARCHIVE | docs/archive/source_snapshots/ec2_deployment_source.zip | Snapshot cũ khác current; giữ lịch sử, tách khỏi hướng dẫn đang dùng | LOW, cập nhật exporter và index |
| docs/soft_delete_phase1_source.zip | ARCHIVE | docs/archive/source_snapshots/soft_delete_phase1_source.zip | Bằng chứng Phase 1, không xóa theo tuổi | LOW |
| docs/soft_delete_phase2_source.zip | ARCHIVE | docs/archive/source_snapshots/soft_delete_phase2_source.zip | Bằng chứng Phase 2/migration | LOW |
| docs/soft_delete_phase3_source.zip | ARCHIVE | docs/archive/source_snapshots/soft_delete_phase3_source.zip | Bằng chứng Phase 3; exporter sau này ghi output vào data/releases, không ghi đè snapshot | LOW |
| docs/SOFT_DELETE_FULL_CODE.md | ARCHIVE | docs/archive/source_snapshots/SOFT_DELETE_FULL_CODE.md | Source nhúng lịch sử, giữ nguyên byte | LOW |
| docs/SOFT_DELETE_PHASE2_FULL_CODE.md | ARCHIVE | docs/archive/source_snapshots/SOFT_DELETE_PHASE2_FULL_CODE.md | Source nhúng lịch sử, giữ nguyên byte | LOW |
| docs/SOFT_DELETE_PHASE3_FULL_CODE.md | ARCHIVE | docs/archive/source_snapshots/SOFT_DELETE_PHASE3_FULL_CODE.md | Source nhúng lịch sử, giữ nguyên byte; output mới tách data/releases | LOW |
| data/control/ui_*.log (14 file chốt trong manifest) | REMOVE | — | Stdout AppTest/FakeS3/FakeDynamo, có marker kiểm thử; không caller trong code/config/script. Kết luận kiểm thử được giữ trong báo cáo/manifest | LOW; không áp dụng wildcard cho log khác |
| data/control/performance_before.log, performance_after.log | REMOVE | — | Stdout fake benchmark; dữ liệu số còn nguyên trong before/after.json và docs/performance_results.json, đã đối chiếu bằng nhau | LOW |
| collectors/__pycache__/*.pyc hiện có | IGNORE | giữ tại chỗ | Collector đang chạy có thể tái tạo; không xóa đuổi theo tiến trình | NONE |
| .venv/ | IGNORE + KEEP local | — | Runtime đang dùng; đã ignore và exporter/build loại trừ | NONE |
| .streamlit/secrets.toml và phase*.bak | KEEP / REVIEW | — | Sensitive/config phục hồi; không in/copy/xóa | NONE |
| data/raw,current,history,clean,analytics và các control còn lại | KEEP | — | Dữ liệu thật, fence/lock/state triển khai; không dọn theo tuổi/đuôi file | NONE |
| data/control/performance_before.json, performance_after.json | KEEP | — | Số liệu benchmark trước/sau cần giữ cho báo cáo | NONE |
| data/control/ec2_tunnel*.log, data/tools, data/releases/ec2-source.tar.gz | KEEP / IGNORE | — | Vận hành/tunnel/deploy input; chưa chứng minh thừa | NONE |
| dashboard/passwords.py | KEEP | — | Tên rõ trách nhiệm, snake_case; đổi password_utils không có lợi rõ | NONE |
| dashboard/s3_store.py | KEEP | — | Lưu accounts và activity/profile, không chỉ account; account_store sẽ sai nghĩa | NONE |
| user_storage, personal_service, job_admin_service, moderation_projection | KEEP | — | Tên đúng trách nhiệm và convention | NONE |
| moderation_store, s3_moderation_store, deploy_moderation_phase2/3 và sql/ | KEEP | — | Compatibility, gate, migration/rollback còn dependency | NONE |
| config/job_schema.json, skills.json | REVIEW | — | Không thấy caller trực tiếp nhưng là config/hợp đồng dữ liệu | NONE |
| tests/ và docs hướng dẫn | KEEP | — | Giữ coverage, báo cáo, bàn giao | NONE |
| .gitignore | chỉnh rule | — | Thêm *.tmp, tmp/, temp/, .cache/, .env/.env.* có ngoại lệ example; không ignore mù .vscode | LOW |
| README.md, docs/archive/source_snapshots/README.md | ADD | như tên | Index cấu trúc, chạy/test local, vị trí archive/output và giới hạn deploy | NONE |

## Dependency cần cập nhật

- app.py: st.Page file mới; giữ title/vị trí và URL System_Status (đã kiểm tra Streamlit source_util/page local để xác định URL cũ).
- tests/benchmark_pages.py, ui_vietnamese_smoke.py, ui_performance_safety.py: runpy/AppTest/importlib trỏ file mới.
- docs/UI_VIETNAMESE.md, PERFORMANCE_LOCAL.md: đường dẫn source hiện hành mới.
- utils/export_ec2_source.py và export_soft_delete_source.py: output mới ở data/releases (đã ignore), không ghi package generated vào docs hoặc ghi đè archive. Bao gồm README nếu cần cho bàn giao. Không chạy provisioning.
- Historical audit JSON và source nhúng ZIP/FULL_CODE giữ nguyên nội dung; README archive và ghi chú trong báo cáo cũ giải thích old → new. Đường dẫn trong snapshot lịch sử không phải dependency thực thi hiện tại.
- Không có Python import tên 1_System_Status; chỉ có file-path reference nên không thêm compatibility wrapper để tránh tạo duplicate page.

## Cách kiểm tra và rollback

Chỉ remove các log đã chốt hash/path/marker và xác minh không caller; các log tunnel/current-run khác KEEP. Không xóa bất kỳ JSON/CSV/Parquet hay secrets. Không xóa thư mục dữ liệu hoặc runtime cache của tiến trình đang chạy.

Sau sửa: toàn bộ unit tests, bốn UI smoke, test đường dẫn/URL/navigation, syntax/import offline, Streamlit server loopback health. Kiểm tra exporter trong root tạm (output tạm, không ghi đè snapshot thật), an toàn archive và không mang .venv/data/secrets. Kiểm tra hash archive trước/sau và tập file dữ liệu: cho phép đúng log đã xác minh, ghi riêng mọi thay đổi do collector đồng thời. Nếu lỗi do remove thì restore artifact; nếu rename thì sửa caller hoặc rollback.

Kế hoạch đã thực hiện; kết quả ở phần cuối. Không deploy sau khi test.

## Manifest REMOVE chốt trước thay đổi

| Current Path | Action | New Path | Reason | Risk |
|---|---|---|---|---|
| `data/control/performance_after.log` | REMOVE | — | 10905 byte; test markers/benchmark stdout; không runtime reader | LOW |
| `data/control/performance_before.log` | REMOVE | — | 12399 byte; test markers/benchmark stdout; không runtime reader | LOW |
| `data/control/ui_moderation_local.log` | REMOVE | — | 8391 byte; test markers/benchmark stdout; không runtime reader | LOW |
| `data/control/ui_moderation_smoke_final.log` | REMOVE | — | 8391 byte; test markers/benchmark stdout; không runtime reader | LOW |
| `data/control/ui_moderation_smoke_optimized_final.log` | REMOVE | — | 3660 byte; test markers/benchmark stdout; không runtime reader | LOW |
| `data/control/ui_moderation_smoke_performance.log` | REMOVE | — | 3660 byte; test markers/benchmark stdout; không runtime reader | LOW |
| `data/control/ui_performance_safety_final.log` | REMOVE | — | 997 byte; test markers/benchmark stdout; không runtime reader | LOW |
| `data/control/ui_performance_safety_optimized_final.log` | REMOVE | — | 713 byte; test markers/benchmark stdout; không runtime reader | LOW |
| `data/control/ui_performance_safety_performance.log` | REMOVE | — | 713 byte; test markers/benchmark stdout; không runtime reader | LOW |
| `data/control/ui_registration_smoke_final.log` | REMOVE | — | 1941 byte; test markers/benchmark stdout; không runtime reader | LOW |
| `data/control/ui_registration_smoke_optimized_final.log` | REMOVE | — | 1941 byte; test markers/benchmark stdout; không runtime reader | LOW |
| `data/control/ui_registration_smoke_performance.log` | REMOVE | — | 1941 byte; test markers/benchmark stdout; không runtime reader | LOW |
| `data/control/ui_vietnamese_local.log` | REMOVE | — | 3739 byte; test markers/benchmark stdout; không runtime reader | LOW |
| `data/control/ui_vietnamese_smoke_final.log` | REMOVE | — | 11520 byte; test markers/benchmark stdout; không runtime reader | LOW |
| `data/control/ui_vietnamese_smoke_optimized_final.log` | REMOVE | — | 11520 byte; test markers/benchmark stdout; không runtime reader | LOW |
| `data/control/ui_vietnamese_smoke_performance.log` | REMOVE | — | 11520 byte; test markers/benchmark stdout; không runtime reader | LOW |

## Kết quả hoàn thành

### Cleanup, rename và archive

- Đã rà soát metadata **14.372 file / 2.769 thư mục** (13.824 file thuộc .venv; 548 file ngoài .venv), đối chiếu dependency tĩnh từ audit trước và tìm lại đường dẫn trong source/test/config/script/docs hiện hành. Syntax check 79 file Python.
- **REMOVE: 16 log kiểm thử**, đúng danh sách/hash ở manifest; tổng **93.951 byte = 91,75 KiB = 0,0896 MiB**. Chỉ log stdout của fake-client UI/benchmark; không JSON/CSV/Parquet, lock, marker, state triển khai hoặc dữ liệu thật nào bị xóa. Numeric benchmark JSON vẫn nguyên và bằng bản tổng hợp trong docs/performance_results.json.
- **RENAME: 1 file Python**, dashboard/pages/1_System_Status.py → dashboard/pages/system_status.py. File trang giữ nguyên byte, không sửa nghiệp vụ. Tên cũ có số/viết hoa không cần thiết vì st.navigation định thứ tự. URL cũ **System_Status** được đặt tường minh, title/vị trí không đổi. Không thêm page wrapper trùng chức năng. Không đổi tên folder runtime.
- **ARCHIVE: 7 file** theo bảng kế hoạch vào docs/archive/source_snapshots/; SHA256 từng file trước/sau giống nhau. Đây là 4 ZIP + 3 FULL_CODE lịch sử, không xóa tài liệu/bằng chứng và không regenerate nội dung cũ. Archive chỉ làm gọn vị trí, không tiết kiệm byte.
- **KEEP:** .venv đang dùng, toàn bộ tests/logic, tài liệu kiến trúc/auth/moderation/performance/deploy, pipeline/manual CLI, legacy moderation gates/migration/SQL. passwords.py/s3_store.py và các module có tên đúng trách nhiệm không đổi tên để tránh churn.
- **REVIEW:** config/skills.json, job_schema.json; secrets backup; control/deploy scripts theo thời điểm; tunnel log/tool; source tar phát hành. Không xóa/chuyển chúng trong đợt này.
- **IGNORE:** .venv/cache/log/runtime đã có rule; bổ sung *.tmp, tmp/, temp/, .cache/, .env, .env.* và ngoại lệ !.env.example/!.env.*.example. Chưa có .vscode trong project, không thêm rule che config chia sẻ một cách mù quáng. Collector cache đang được dùng/tái tạo giữ nguyên và ignore.

### Dependency, import và tài liệu đã cập nhật

| File | Thay đổi |
|---|---|
| dashboard/app.py | st.Page trỏ system_status.py và giữ URL System_Status |
| tests/benchmark_pages.py | runpy path mới |
| tests/ui_vietnamese_smoke.py | AppTest path mới; thêm kiểm tra đủ 10 trang ADMIN đúng thứ tự, URL cũ và chuyển trang qua navigation thật |
| tests/ui_performance_safety.py | importlib path mới |
| docs/UI_VIETNAMESE.md, PERFORMANCE_LOCAL.md | Đường dẫn source hiện hành mới |
| utils/export_ec2_source.py | Generated ZIP sang data/releases; thêm README |
| utils/export_soft_delete_source.py | ZIP/FULL_CODE mới sang data/releases; không ghi đè archive; bổ sung source/test dependency closure hiện tại |
| CLEANUP_ANALYSIS.md | Ghi chú rõ bảng cũ là inventory lịch sử và mapping mới |
| README.md | Thêm index cấu trúc, chạy/test local, tài liệu, export và quy tắc deploy |
| docs/archive/source_snapshots/README.md | Index snapshot và old → new; cảnh báo code nhúng theo thời điểm |
| .gitignore | Bổ sung temp/cache/environment như trên |

Không có Python import `1_System_Status` để đổi: các caller dùng đường dẫn string. Đã sửa toàn bộ caller active qua st.Page/runpy/AppTest/importlib. `import streamlit as st` được thêm trong UI test để wrap Page kiểm tra registry; không đổi import backend nghiệp vụ. Chuỗi tên cũ trong snapshot/audit lịch sử được giữ có chú thích, không phải broken executable dependency.

Khi rà exporter phát hiện file-list Phase 3 cũ thiếu các module mới (auth/registration/cache) và test dependency. Exporter hiện lấy source/test/config/SQL/deploy liên quan từ các thư mục hiện hành, loại cache/backup, giữ secrets/runtime ngoài package; không đụng tài nguyên AWS. Không đổi bucket/key phát hành hoặc build_release output. Hai exporter vẫn là thao tác tạo file local do người dùng chủ động chạy; không tạo lại package thật trong project ở task này.

### Kết quả kiểm thử

| Kiểm tra | Kết quả |
|---|---|
| Unit tests trước | 95 PASS, 42,773 giây |
| Unit tests sau | 95 PASS, 44,475 giây |
| UI registration/auth | PASS: email login USER/ADMIN, signup USER, profile, pending save/apply, retry/disabled |
| UI moderation | PASS: ADMIN confirmation/cancel/delete/restore/audit/filter và USER bị chặn |
| UI tiếng Việt + rename | PASS: GUEST, dashboard, Saved/Applications, navigation order/URL, System Status, Crawl/Data Quality và role guard |
| UI performance safety | PASS: revision invalidation/fail closed, Athena timeout/failure, page import không gọi AWS |
| Syntax/naming | 79 file Python compile in-memory; đều lowercase_snake_case |
| Offline import | 26 module/page import thành công khi boto3 client/session bị chặn |
| Streamlit startup | Server loopback 127.0.0.1, /_stcore/health 200 ok; server kiểm thử đã đóng |
| ZIP export local tạm | EC2 124 entries, Phase 3 124 entries, zip CRC OK; page mới có, page cũ không có |
| Tar release local tạm | 102 entries, page mới có; không .venv/data/secrets/cache |

Hai exporter + build_release được chạy **trong bản sao thư mục tạm**, kèm fake sentinel để chứng minh không lẫn credential/runtime. Không copy secrets thật vào sandbox. Snapshot archive thật không bị ghi đè. Các unit/UI dùng FakeS3/FakeDynamo/FakeAthena; không chạy live verifier, không crawl, migration hoặc deploy. Cảnh báo Streamlit ScriptRunContext/deprecation là nonfatal. Thời gian suite không phải benchmark hiệu năng.

### Bảo toàn dữ liệu, docs và tests

Tại snapshot kiểm tra sau sửa, 372 file baseline trong vùng data/secrets được đối chiếu: 16 file bị mất là đúng log đã chứng minh test/temp; **356 file còn lại giữ nguyên SHA256**, không có thay đổi/đường dẫn mới ngoài kế hoạch. Không mất dữ liệu thật hoặc secrets. Snapshot này khác đợt audit trước có collector ghi đồng thời; không suy ra collector đã tắt hoặc AWS không có hoạt động riêng.

Toàn bộ file tests ban đầu vẫn tồn tại, không bỏ test/coverage; 3 caller test được cập nhật. Toàn bộ docs ban đầu vẫn tồn tại tại đường dẫn cũ hoặc archive theo mapping, 7 snapshot giữ nguyên hash. Không sửa schema/enum/API nghiệp vụ, tên tài nguyên AWS, systemd service hoặc pipeline. Không có tác động từ task tới AWS; không xác nhận trạng thái EC2 hiện tại bằng source local.

Backup để rollback local ở `%TEMP%/vnjob-refactor-20261031/rollback.zip`; không nằm trong source, không chứa secrets thật. Không có test fail nên không cần restore. Kết quả máy đọc: docs/refactor_validation.json (gồm hash archive, manifest log và kiểm thử).

### Dung lượng thực đo

Gross artifact đã remove: **93.951 byte (~0,09 MiB), không phải GB**. Bảy archive giữ lại nguyên dung lượng; rename không tiết kiệm byte. `.venv` và dữ liệu không dọn. Net toàn project còn chịu ảnh hưởng README/báo cáo mới và hoạt động ngoài task; số snapshot dưới đây không thay cho thống kê gross file đã xóa.

| Mốc | File | Thư mục | Byte | MiB |
|---|---:|---:|---:|---:|
| Trước | 14,372 | 2,769 | 521,024,351 | 496.888 |
| Sau snapshot | 14,360 | 2,771 | 520,967,490 | 496.833 |

Chênh lệch snapshot: giảm 56,861 byte (0.0542 MiB). Dòng số đo này và phần metadata ghi sau snapshot làm kích thước cuối lệch nhẹ; không thể hiện mức giảm hiệu năng hay chi phí AWS.

**PROJECT LOCAL ĐÃ ĐƯỢC DỌN GỌN VÀ CHUẨN HÓA TÊN FILE/FOLDER. KHÔNG XÓA DỮ LIỆU THẬT. KHÔNG THAY ĐỔI TÀI NGUYÊN AWS. CHƯA DEPLOY EC2.**
