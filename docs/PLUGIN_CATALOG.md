# Tìm plugin trong FL Plugin Database

`fl_search_plugins` tra thư mục Plugin Database ngay cả khi FL Studio đã đóng.
Tool đọc tên và vị trí `.fst` cùng metadata `.nfo` có sẵn. FL Studio xử lý nội
dung preset khi nạp qua Browser hoặc Plugin Picker.

## Cấu hình

Đặt `FL_MCP_PLUGIN_DATABASE_ROOT` trong `env` của server thành đường dẫn tới
`Presets\Plugin database` trong FL User data folder của bạn. Có thể dùng cấu hình
`.local/mcp.plugin-catalog.config.json` trên máy phát triển. Khởi động lại kết
nối MCP để client cập nhật danh sách tool. Cờ I3 và I4 có thể bật độc lập.

## Tìm và chọn preset

| Tham số | Cách dùng |
|---|---|
| `query` | Từ khóa trong tên, thư mục, hãng, định dạng hoặc category đọc được từ `.nfo` |
| `kind` | `generator`, `effect` hoặc `all` |
| `group` | Tên thư mục chính xác, bỏ qua hoa thường, ví dụ `Drums` |
| `source` | `favorite` cho `Generators`/`Effects`, `installed` cho `Installed`, hoặc `all` |
| `start`, `limit` | Trang kết quả. Mặc định 20, tối đa 50 mục. Dùng `next_start` cho trang sau |

Ví dụ tìm Serum 2 trong nhóm nhạc cụ và ưu tiên mục do bạn sắp xếp.

```json
{"query":"Serum 2","kind":"generator","source":"favorite"}
```

Phân biệt kết quả bằng `relative_path` hoặc `preset_path`. Tên trùng vẫn có thể
là preset khác hoặc định dạng khác. Tool xếp tên khớp chính xác lên trước và ưu
tiên mục sắp xếp khi độ khớp tên bằng nhau. Các từ khóa cần cùng xuất hiện trong
dữ liệu tìm kiếm. Để chọn theo chức năng âm nhạc, dùng tên và nhóm thư viện mà
bạn đã đặt. Ví dụ `kind=generator, group=Drums`.

`metadata_source=sidecar` là thông tin từ `.nfo` cạnh preset. Với mục sắp xếp
thiếu `.nfo`, tool có thể trả `installed_name_match` nếu chỉ có đúng một mục
trùng tên file và loại plugin trong `Installed`. Các trường chưa xác định để
`null`. Kết quả là danh mục theo file FL đã lưu, nên cần xác minh instance thật
sau khi nạp bằng `fl_read_plugin`.

## Nghiệm thu Windows

Thư viện tại thời điểm thử gồm 263 mục generator và 464 mục effect trong nhóm
sắp xếp, cùng 932 mục trong `Installed`. Serum 2 trả `VST3` và `Xfer Records`.
Tìm theo `Drums` trả chín mục generator. ValhallaSupermassive có đường dẫn riêng
cho mục do người dùng sắp xếp và mục VST3 do FL quét.
