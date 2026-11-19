# Source snapshot lịch sử

Các file dưới đây được chuyển từ `docs/` ngày 31/10/2026, giữ nguyên byte/SHA256. Chúng là tài liệu theo giai đoạn, không phải source current để chạy/deploy. Những đường dẫn cũ và code nhúng bên trong được giữ nguyên để không viết lại lịch sử.

| Tên file | Vai trò |
|---|---|
| soft_delete_phase1_source.zip | Source moderation Phase 1 |
| soft_delete_phase2_source.zip | Source moderation Phase 2 |
| soft_delete_phase3_source.zip | Source moderation Phase 3 tại thời điểm xuất |
| ec2_deployment_source.zip | Source EC2 tại thời điểm xuất |
| SOFT_DELETE_FULL_CODE.md | Full code Phase 1 |
| SOFT_DELETE_PHASE2_FULL_CODE.md | Full code Phase 2 |
| SOFT_DELETE_PHASE3_FULL_CODE.md | Full code Phase 3 |

Old path `docs/<tên file>` → new path `docs/archive/source_snapshots/<tên file>`. Các đường dẫn trong CLEANUP_ANALYSIS.md và docs/cleanup_audit.json là inventory lịch sử trước khi chuyển; tra mapping này để tìm file hiện tại.

Source hiện hành nằm ở thư mục project, xem [README chính](../../../README.md). Hướng dẫn moderation hiện tại ở [Phase 3](../../SOFT_DELETE_PHASE3.md), [Phase 2](../../SOFT_DELETE_PHASE2.md), [Phase 1](../../SOFT_DELETE.md).

`dashboard/pages/1_System_Status.py` trong snapshot đã đổi tên thành `dashboard/pages/system_status.py` ở source hiện hành; URL công khai vẫn là `System_Status`.

Các exporter trong utils/ ghi output mới vào data/releases/ (đã ignore), không ghi đè những file ở đây. Không tự động extract, import hoặc deploy snapshot lịch sử.
