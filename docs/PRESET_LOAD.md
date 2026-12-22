# I6 — Nạp preset có xác minh

I6 ghi lại preset và đích trước thao tác giao diện. Sau đó MCP đọc Channel Rack
hoặc Mixer để xác minh plugin xuất hiện ở đúng vị trí. Tool I6 thực hiện đọc FL
và ghi journal. Agent hoặc người dùng thao tác trong giao diện FL Studio.

## Cấu hình

Dùng `.local/mcp.preset-load.config.json` trên máy phát triển. Để bật trong
cấu hình khác, dùng cấu hình I3 với executable agent-desktop đã pin, đặt
`FL_MCP_PLUGIN_DATABASE_ROOT` như I5 và thêm `--preset-load-state-root` với
đường dẫn journal local. Cấu hình I6 gồm 74 tools. Có thể bật thêm I4 để nối
tiếp công đoạn giao file. [Cấu hình I3](DESKTOP_BACKEND.md) · [Cấu hình I5](PLUGIN_CATALOG.md)

## Thao tác

1. Save As và collect một bản sao bằng tool artifact hiện có. Giữ bản sao
   đang mở, dừng playback, tắt Record và đối chiếu project bằng giao diện.
2. Tìm bằng `fl_search_plugins`. Gửi `relative_path`, `project_job_id` và ghi
   chú quan sát cho `fl_prepare_plugin_load`. Với effect, thêm `mixer_index`
   và `slot`. `slot=0` tương ứng Slot 1 trong FL. Xác nhận slot trống qua UI
   vì `valid=false` từ API cũng có thể là plugin không đọc được.
3. Chọn đúng mục trong FL Browser. Với generator, dùng **Open in new channel**
   từ menu ngữ cảnh. Với effect, kéo preset vào đúng slot trống đã quan sát.
4. Gọi `fl_verify_plugin_load` với `load_id` và ghi chú về kết quả nhìn thấy.
   `verified` xác nhận metadata plugin và đích. Với generator, MCP kiểm thêm
   một channel mới ở cuối và tên, index, routing của các channel trước đó.
   Với effect, MCP kiểm metadata của các slot còn lại trên cùng insert.
5. Lưu kết quả vào một bản Save As mới nếu cần lưu công việc. Sau khi lưu, có thể
   mở lại và dùng `fl_read_plugin` để kiểm tra hai vị trí.

`fl_plugin_load_status()` đọc journal hiện hành, kể cả sau khi MCP khởi động
lại. Nếu kết quả `needs_review` hoặc chưa có phản hồi, quan sát FL rồi dùng
`fl_verify_plugin_load` để đọc lại. Dùng `fl_abandon_plugin_load` để đóng journal
sau khi đối chiếu. Abandon chỉ ghi kết quả xử lý. Quyết định nạp lần khác cần
một lượt prepare riêng sau khi đã kiểm tra project.

Tên plugin kỳ vọng đến từ metadata `.nfo`, hoặc tên mục `.fst` nếu thiếu metadata.
Nếu tên preset tự đặt làm kết quả không khớp tên plugin, dùng mục `Installed`
có đúng tên plugin hoặc xác minh theo giao diện. Journal pin SHA của file
preset và bản sao đã collect. Đường dẫn file đang mở vẫn do người thao tác đối
chiếu. Kết quả không chứng minh toàn bộ tham số ẩn hoặc trạng thái nội bộ của preset.

## Nghiệm thu

Đã thử FL Studio 26.1.7.5654/API 45. `Generators/Instrument/Serum 2.fst` tạo
channel thứ năm `Serum 2 #2`. `Effects/Valhalla/ValhallaSupermassive.fst` nạp
vào Insert 3, Slot 1. Đã lưu bản thử. Các lệnh prepare và verify
chạy ở các process MCP riêng. Lượt nhắm slot đã có plugin bị từ chối. Lượt xác
minh khi slot vẫn trống ghi `needs_review`. Các lỗi đường dẫn thiếu, tên sai và
đổi project/preset có kiểm thử riêng.

Lượt Open đầu tiên đóng hộp thoại và giữ SHA của bản lưu. Tuy vậy FL hiện
Playlist trống và API trả `valid=false` cho hai vị trí. Cần đọc lại metadata sau
khi FL nạp xong để xác nhận lưu và mở lại. Kết quả từng lượt có trong hồ sơ I6
trên máy thử.

Sau khi đóng hẳn FL Studio và mở lại bản thử, MCP đọc được Serum 2 trên
channel thứ năm và ValhallaSupermassive ở Insert 3, Slot 1. Playlist hiện đủ
Intro, Main, Variation, Outro và lane Tempo. Thời lượng vẫn là 27,616 giây.
SHA-256 của bản lưu khớp với trước khi mở lại. Chưa xác định được nguyên nhân
lượt mở đầu tiên trả về Playlist trống.
