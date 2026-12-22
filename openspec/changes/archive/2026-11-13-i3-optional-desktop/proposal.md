## Why

FL MCP1.0.1 đã có workflow artifact nhưng Save As/Open/export vẫn thao tác UI
bên ngoài. Agent-desktop1.2.0 trên host đọc được Windows file dialog và SetValue
đúng filename; giao diện chính/menu FL không cung cấp ref thực dụng. I3 đưa phần
đã xác minh vào backend tùy chọn, giữ thao tác quan sát–hành động–đọc lại.

## What Changes

- Backend native executable pin SHA/version, CLI bounded/no shell và lưu evidence local.
- Quan sát chỉ cửa sổ FL64.exe; file-dialog actions ràng buộc process generation,
  window, loại file, artifact job và xác nhận project của operator.
- Stage filename rồi submit riêng; journal durable trước mỗi hành động, không retry
  khi unknown, review chỉ quan sát/ghi nhận. Không điều khiển tùy ý desktop.
- Optional MCP tools và CLI/doctor; mặc định giữ hợp đồng64tools.
- Probe Save As/Open/WAV filename, export settings và plugin selector thật; phần
  không có UIA giữ assisted UI và ghi rõ giới hạn.
- Khôi phục runtime hiện tại sang Python3.12 do Python3.10 cũ không còn.

## Capabilities

### New Capabilities
- `optional-desktop`: thao tác file dialog với read-back và nhật ký không replay.

### Modified Capabilities
- Không thay hợp đồng tools hiện hành; các tool UI chỉ đăng ký khi bật explicit.

## Impact

Python server/CLI, tests, docs, OpenSpec và gói Windows. Không sửa controller
MIDI, cấu hình MIDI FL, code agent-desktop, binary FL/FLP hoặc private API.
Nghiệm thu local; máy thứ hai/Windows sạch vẫn chờ theo yêu cầu người dùng.
