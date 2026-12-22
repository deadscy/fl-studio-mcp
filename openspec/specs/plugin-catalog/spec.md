# plugin-catalog Specification

## Purpose
Cho agent tra nhạc cụ và hiệu ứng trong Plugin Database của người dùng để chọn
preset phù hợp và lấy đường dẫn nạp qua FL Studio.

## Requirements

### Requirement: Configured read-only search

Server SHALL đăng ký một tool tìm kiếm chỉ đọc khi Plugin Database được cấu hình.

#### Scenario: FL is closed

- **WHEN** agent tìm preset trong root đã cấu hình
- **THEN** dữ liệu được đọc từ filesystem và không cần gọi MIDI hoặc giao diện

### Requirement: Preset-specific results

Tool SHALL lọc theo loại, nhóm, từ khóa và nguồn, rồi trả từng đường dẫn `.fst`
qua phân trang cùng metadata đã đọc được.

#### Scenario: A favorite matches one Installed entry

- **WHEN** mục yêu thích thiếu metadata và có đúng một mục cùng tên và loại
- **THEN** kết quả có thể dùng `.nfo` tương ứng và ghi rõ nguồn ghép

#### Scenario: Multiple Installed entries match

- **WHEN** có nhiều định dạng trùng tên và loại
- **THEN** các đường dẫn giữ riêng và favorite không nhận metadata suy đoán
