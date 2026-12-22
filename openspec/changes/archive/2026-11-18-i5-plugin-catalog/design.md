## Context

Thư viện người dùng có cây `Generators`, `Effects` và `Installed`. Các mục do
người dùng sắp xếp lưu `.fst`. Hầu hết metadata nằm cạnh mục `Installed`.

## Decisions

- Cấu hình đường dẫn thư mục ở cấp server. Mỗi lần tìm đọc danh sách mới và
  sắp xếp ổn định để phân trang.
- Dùng tên file và loại plugin để nối metadata từ Installed nếu chỉ có một
  ứng viên. Trả đường dẫn từng preset và nguồn metadata.
- Dùng đường dẫn và `.nfo` để tra catalog. Để FL Studio xử lý nội dung `.fst`
  và dùng tool hiện có xác minh plugin sau khi nạp.
