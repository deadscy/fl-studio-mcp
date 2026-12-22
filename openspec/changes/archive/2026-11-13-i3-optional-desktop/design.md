## Context

CLI agent-desktop đã cài1.2.0, JSON envelope2.6. Native file dialog có filename
textfield1001 bên trong FileNameControlHost, FileTypeControlHost, button1/2.
Ctrl+Shift+S từ Mixer mở preset FST; bắt buộc kiểm tra extension thay vì title.

## Goals / Non-Goals

Mục tiêu: owned Save As, mở lại bản copy đã collect và chọn đường dẫn WAV từ
artifact job. Giữ API MIDI cho trạng thái/guard, UIA cho file dialog. Export
settings/plugin/clip canvas vẫn cần operator nếu chưa đọc được UIA.

## Decisions

1. Subprocess native exe absolute, pin SHA/version, timeout/output cap; không shell,
   không headed input, không fallback coordinate, không generic desktop tool.
2. Optional tools qua flags serve/desktop CLI; khi tắt không thay64tools hiện có.
3. Stage và submit là hai lệnh explicit. Journal/active marker flush trước write,
   lưu raw responses local. Unknown/crash chặn lệnh mới qua restart.
4. Mỗi action fresh inventory + snapshot đầy đủ, pin PID/process_instance/window.
   Filename value/type phải khớp trước submit; target path lấy từ owned artifact.
5. Đọc file sau Save As qua collector hiện có; reopen kiểm hash/title/native state
   nhưng không tuyên bố nội dung/active source path đã machine verified.
6. Chọn WAV filename chỉ chuyển sang render settings; không tự Start hay collect
   render trước khi operator hoàn tất. Review không replay hoặc chứng minh outcome.

## Risks / Trade-offs

UI thay đổi giữa observation/action; adapter kiểm ref identity nhưng không đảm bảo
transaction với FL. Semantic click có thể delivered_unverified; bắt buộc đọc độc lập.
Same-user malicious process/path races không thuộc sandbox của I3. Log/snapshot
chứa desktop metadata, chỉ local và không đóng gói release. Localized dialog hoặc
provider khác có thể bị từ chối; giữ assisted workflow.

## Migration Plan

Backup source/protected files; giữ venv hỏng riêng, tạo Python3.12 venv; chạy baseline.
Triển khai/tests, live copy/render dialog probes, build offline và profile cài riêng.
Bật backend bằng executable/SHA explicit; không tự sửa client config global.

## Open Questions

Khả năng export settings/plugin selector sẽ được chốt bằng probe thật, không suy
từ file dialog. Windows sạch/máy thứ hai tiếp tục chờ.
