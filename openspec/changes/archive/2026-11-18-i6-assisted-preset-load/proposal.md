## Why

Agent đã tìm được preset từ I5. Cần lưu vị trí dự kiến và xác minh sau khi chọn
mục đó trong FL Studio để biết plugin nào thực sự nằm ở đích.

## What Changes

- Chuẩn bị nạp một preset generator lên channel mới hoặc effect vào slot trống.
- Ghi journal với catalog, fingerprint file, project copy và đích dự kiến.
- Xác minh kết quả qua MIDI đọc và giữ trạng thái khi quan sát chưa đủ.

## Capabilities

### New Capabilities

- `assisted-preset-load`: Chuẩn bị và đọc lại tải preset qua UI.

### Modified Capabilities

## Impact

Thêm bốn tool tùy chọn khi bật I3, I5 và state root I6. Agent dùng Browser của
FL Studio để thực hiện thao tác. Kiểm thử trên bản sao project.
