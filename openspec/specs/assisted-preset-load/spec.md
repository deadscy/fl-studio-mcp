# assisted-preset-load Specification

## Purpose
Giúp agent nạp preset đã chọn trong Plugin Database vào đúng đích của bản sao
project và xác minh metadata qua các phép đọc FL Studio.

## Requirements

### Requirement: Observe and prepare the destination

Workflow SHALL ghi intent cho một mục catalog, bản sao đã collect và đích
đọc được từ FL trước khi operator nạp bằng UI.

#### Scenario: Occupied Mixer slot

- **WHEN** API đọc được plugin tại slot được chọn
- **THEN** từ chối chuẩn bị trước thao tác UI

### Requirement: Verify the resulting plugin

Workflow SHALL xác minh tên và vị trí bằng đọc lại FL sau khi nạp.

#### Scenario: Generator appended

- **WHEN** FL thêm đúng một channel mới ở cuối và API báo đúng tên plugin
- **THEN** ghi kết quả verified cho metadata ở index mới

#### Scenario: Effect loaded

- **WHEN** API đọc đúng effect tại slot trống đã chọn và các slot khác khớp
- **THEN** ghi kết quả verified, giữ việc đối chiếu preset trong phạm vi quan sát

### Requirement: Persistent review without replay

Workflow SHALL lưu checkpoint, quan sát lại sau khi MCP khởi động và giữ kết
quả chưa xác minh để review hoặc đóng lượt có ghi chú.

#### Scenario: No readable plugin after attempt

- **WHEN** đích vẫn trống, không đọc được hoặc có tên chưa khớp
- **THEN** lưu needs_review và không thực hiện lệnh UI
