## Context

I3 xác minh cửa sổ và hỗ trợ file dialog. I5 trả đường dẫn `.fst`. Plugin
metadata MIDI đọc theo index channel hoặc Mixer index/slot.

## Decisions

- Khoanh đúng mục catalog và ráp fingerprint bao gồm bản sao project đã collect.
- Lưu mốc trước thao tác và snapshot sau khi nạp. Dùng tên plugin API từ đích,
  phân biệt tên hiển thị do FL đổi khi tạo thêm instance.
- Giữ journal chưa rõ và xác minh lại bằng đọc. Điều hành UI qua Browser với
  Computer Use hoặc thao tác người dùng.

## Risks / Trade-offs

- API không chứng minh nội dung ẩn của preset hoặc đường dẫn project đang hoạt
  động. Đối chiếu thị giác vẫn cần thiết.
- Chỉ kiểm thử trường hợp thêm channel cuối và effect vào slot quan sát trống.
