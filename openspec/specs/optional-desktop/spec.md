# optional-desktop Specification

## Purpose
Cung cấp backend UI Windows tùy chọn cho các hộp thoại file FL Studio đã được
probe thực tế. Giữ cầu nối MIDI và hợp đồng mặc định, chỉ thao tác trên artifact
job sở hữu, tách stage/submit và xác minh kết quả độc lập để giữ mọi intent chưa
rõ kết quả qua restart mà không tự gửi lại thao tác.

## Requirements

### Requirement: Optional UI backend
Server SHALL chỉ đăng ký tools desktop khi operator bật executable và SHA explicit;
khi tắt SHALL giữ hợp đồng64tools1.0. Backend SHALL không gửi MIDI writes.

#### Scenario: Default server
- **WHEN** server chạy không có cờ desktop
- **THEN** tools/schema mặc định giữ nguyên và không chạy agent-desktop

### Requirement: Guarded owned file dialogs
Backend SHALL chỉ điền/submit file dialog FL cho đường dẫn của artifact job sở hữu,
với stopped/Record off, process generation/window/type/filename khớp observation mới.

#### Scenario: Wrong Save As context
- **WHEN** Save As mở preset FST thay vì project FLP
- **THEN** lệnh lưu project bị từ chối trước mọi UI action

#### Scenario: Existing destination
- **WHEN** output Save As hoặc WAV đã tồn tại
- **THEN** backend từ chối và giữ file hiện có

### Requirement: Durable no-replay recovery
Backend SHALL lưu journal trước mỗi action và giữ unknown/pending qua restart;
submit SHALL không được chạy lại sau khi đã có delivery attempt chưa xác minh.

#### Scenario: Client crash after submit
- **WHEN** process dừng sau publish intent
- **THEN** process mới chỉ quan sát/review, không tự submit lại hoặc fallback

### Requirement: Independent outcome verification
Backend SHALL phân biệt UI dispatch, file verified và content verified; chọn filename
WAV SHALL chỉ trả handoff_required, không tuyên bố render đã hoàn thành.

#### Scenario: Save As succeeded
- **WHEN** dialog biến mất, owned output có file và collector đạt
- **THEN** file_verified true và content_verified false

#### Scenario: Render settings inaccessible
- **WHEN** WAV filename đã submit nhưng settings không có semantic refs
- **THEN** operator hoàn tất settings/Start và collect bằng artifact tools hiện có
