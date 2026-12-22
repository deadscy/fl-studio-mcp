# delivery-workflow Specification

## Purpose
Điều phối hộp thoại FL Studio và các artifact job đã hỗ trợ qua checkpoint có
thể đọc lại để hoàn tất một bản sao FLP và WAV Full song có giám sát.

## Requirements

### Requirement: Opt-in delivery tools

Server SHALL đăng ký ba delivery tools khi bật cấu hình I4 với backend I3.

#### Scenario: Existing configurations

- **WHEN** chạy mặc định hoặc chỉ bật I3
- **THEN** inventory và schema tool tương ứng vẫn giữ nguyên

### Requirement: Sequential owned checkpoints

Workflow SHALL xác minh revision, trạng thái FL và artifact job trước mỗi bước.

#### Scenario: Save and reopen

- **WHEN** stage rồi submit Save As và Open từ một run
- **THEN** Open sử dụng chính bản sao đã thu và xác minh hash cùng dữ liệu đọc mới

#### Scenario: Stale request

- **WHEN** revision hoặc process FL khác checkpoint
- **THEN** từ chối trước dispatch

### Requirement: Recovery without replay

Workflow SHALL ghi intent operation ID trước dispatch và dùng quan sát mới để
phục hồi từ journal I3 đã ghi.

#### Scenario: Crash after I3 verifies Save As

- **WHEN** process mất trước checkpoint I4 nhưng I3 đã xác minh xong
- **THEN** process mới có thể kiểm tra FL và file rồi chuyển sang Open

#### Scenario: Unverified dispatch

- **WHEN** I3 còn pending hoặc cần review
- **THEN** recovery giữ trạng thái, chặn chạy lại và cho operator review

### Requirement: Supervised WAV verification

Workflow SHALL bàn giao ở render settings và thu WAV qua bộ kiểm tra PCM hiện có.

#### Scenario: Successful render

- **WHEN** operator xác minh settings, Start và chờ export xong rồi thu job
- **THEN** đánh dấu complete nếu WAV qua các kiểm tra kỹ thuật và lưu bằng chứng
