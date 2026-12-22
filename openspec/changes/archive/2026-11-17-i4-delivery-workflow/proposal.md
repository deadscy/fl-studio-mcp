## Why

Save As, Open và export WAV qua I3 cần giữ nhiều job và theo dõi từng thao tác.
Sau khi process MCP ngắt giữa các bước, agent cần biết bằng chứng nào còn đủ để
tiếp tục mà không bấm lại lệnh đã gửi.

## What Changes

- Thêm một workflow tùy chọn cho bản sao FLP và WAV Full song, dùng các job
  artifact và kiểm soát hộp thoại I3 hiện có.
- Ghi checkpoint theo revision, liên kết intent I3 trước dispatch và phục hồi
  bằng đọc journal, metadata mới và fingerprint file.
- Thêm ba MCP tools và CLI `delivery` chung logic.

## Capabilities

### New Capabilities

- `delivery-workflow`: Điều phối lưu bản sao, mở lại và xuất WAV có giám sát.

### Modified Capabilities

## Impact

Server 1.2.0 có cấu hình I4 riêng. Các tool và cấu hình sẵn có tiếp tục dùng được.
Kiểm thử trên một bản sao riêng với FL Studio 2026 trên host hiện tại.
