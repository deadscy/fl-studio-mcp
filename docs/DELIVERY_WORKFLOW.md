# I4 — Lưu bản sao và xuất WAV có checkpoint

I4 nối Save As, mở lại bản sao và xuất WAV trong một lần chạy có journal.
`fl_delivery_status` trả checkpoint, revision, thao tác tiếp theo và bằng chứng
đã lưu. Mỗi lệnh thay đổi nhận revision hiện tại để chặn lệnh cũ hoặc gửi trùng.

## Bật trong MCP client

Chọn cấu hình `.local/mcp.delivery.config.json` trên máy phát triển. Trên máy
khác, thêm `--delivery-state-root <thư-mục-local>` vào cấu hình I3 cùng flags
pin executable/SHA của agent-desktop. Dùng cùng một artifact root và desktop
state root qua các lần khởi động MCP. Chỉ chạy một client giữ cặp cổng MIDI tại
một thời điểm. Inventory lần lượt là 64 tools ở mặc định, 69 với I3 và 72 với I4.
[Cấu hình I3](DESKTOP_BACKEND.md)

Tool I4 nhận các tham số sau.

| Tool | Tham số | Kết quả |
|---|---|---|
| `fl_delivery_start` | `label`, `expected_main_title`, `operator_note` | Job Save As mới, `run_id`, revision đầu tiên |
| `fl_delivery_status` | `run_id` | Journal và checkpoint I3 đang liên kết, có thể đọc khi FL tắt |
| `fl_delivery_step` | `run_id`, `expected_revision`, `action`, `operator_note` | Một bước và revision mới |

CLI dùng cùng logic. Ví dụ đọc một journal với các cờ I3 và một file JSON
`{"run_id":"<id>"}`.

```powershell
.\.venv\Scripts\python.exe -m flstudio_mcp --config-file .local/mcp.config.json delivery status `
  --desktop-executable $ad --desktop-sha256 $sha --desktop-state-root .local/desktop `
  --delivery-state-root .local/delivery --json-file status.json
```

## Chạy một phiên

1. Gọi `fl_capabilities`. Quan sát đúng project đã lưu, ở Song mode, dừng,
   Record tắt và không có timeline selection. Gọi `fl_delivery_start` với tên
   cửa sổ chính chính xác và ghi nhận điều đã kiểm tra trong `operator_note`.
2. Mở **File → Save as** cho FLP. Gọi `stage`, đối chiếu tên file vừa điền rồi
   gọi `submit` với revision mới. I4 thu bản sao vào artifact job riêng.
3. Mở **File → Open**, lặp `stage` và `submit` cho chính bản sao. Quan sát các
   phần nhạc dự kiến trong Playlist sau khi mở lại.
4. Gọi `prepare_render`. Profile I4 dùng Full song, Cut remainder, stereo
   44.100 Hz và giới hạn đoạn im lặng liên tục 2 giây. Thời lượng kỳ vọng lấy
   từ metadata FL trước render. Mở **File → Export → Wave file** rồi `stage`
   và `submit` để chọn đường dẫn WAV.
5. Tại `render_handoff`, kiểm tra Full song, thời lượng, Cut remainder, stereo,
   WAV 16 hoặc 24-bit integer, tắt split mixer, định dạng phụ và upload. Bấm
   **Start** trong FL. Khi dialog đã đóng và export hoàn tất, gọi `collect_render`
   với ghi chú quan sát. Rate thực tế được kiểm tra từ file WAV.
6. Kiểm tra `complete`, `project_copy`, `reopen_observation` và `render` trong
   journal. PCM lỗi đưa run sang `render_review`. Bằng chứng kỹ thuật và nhận xét
   nghe là hai kết quả riêng.

## Tiếp tục sau gián đoạn

Giữ `run_id` và đọc `status` từ process mới. Nếu `phase=pending`, quan sát FL và
gọi `recover` với revision hiện tại. Recovery đối chiếu cửa sổ, metadata và các
file thuộc run. Nó có thể phục hồi trạng thái staging hoặc ghi nhận kết quả I3
đã xác minh. Mọi dispatch UI cần một lời gọi `stage` hoặc `submit` riêng.

Nếu I3 còn `stage_pending`, `submit_pending` hoặc `needs_review`, đối chiếu dialog
và output, dùng `fl_desktop_review` cho operation còn active rồi `abandon` run.
`abandon` giữ journal và các file đã tạo. Sau khi xử lý dialog, có thể bắt đầu
run mới. Nếu FL đổi process hoặc metadata project thay đổi, dùng run mới.
Giới hạn hiện có của I3/artifact vẫn áp dụng với intent staging 5 phút và job 1 giờ.

Title, PPQ, độ dài và SHA xác nhận cửa sổ, metadata và bytes trên đĩa trong phạm
vi từng phép đọc. Người thao tác vẫn đối chiếu project đang mở và nội dung nhạc.
Các thao tác Piano Roll, chọn plugin, đặt clip và Start render vẫn dùng các bước
có giám sát hiện hành. Profile selection và giữ đuôi vẫn có trong tool artifact riêng.

## Nghiệm thu trên host hiện tại

FL Studio 26.1.7.5654/API 45, Python 3.12.16 và agent-desktop 1.2.0. Run
`a255fe618f4c4dd38af18c2993aa8d10` hoàn tất ở revision 15. Sau Save As, process
MCP thoát mã 42 ở điểm chèn lỗi giữa kết quả I3 và checkpoint I4. Process mới đọc
`pending`, đối chiếu lại bản sao rồi tiếp tục Open. SHA bản sao giữ qua reopen.
WAV 27,617800 giây stereo 44,1 kHz PCM 24-bit đạt cả sáu phép kiểm tra kỹ thuật.
Lượt nghe duyệt WAV I4 và nghiệm thu trên máy khác vẫn để riêng.
[Biên bản kiểm thử](VALIDATION.md)
