## Why

Agent cần tìm nhạc cụ và hiệu ứng có sẵn trong Plugin Database để chọn preset
trước khi thao tác nạp trong FL Studio.

## What Changes

- Thêm một tool tìm plugin theo từ khóa, loại, thư mục và nguồn danh mục.
- Đọc file `.nfo` để bổ sung metadata và trả đường dẫn `.fst` cho từng kết quả.

## Capabilities

### New Capabilities

- `plugin-catalog`: Tra preset FL Studio trong thư mục người dùng cấu hình.

### Modified Capabilities

## Impact

Server đăng ký thêm tool khi có `FL_MCP_PLUGIN_DATABASE_ROOT`. MCP client có thể
tìm catalog độc lập với MIDI và giao diện FL.
