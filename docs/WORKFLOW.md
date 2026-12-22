# Giai đoạn D — pattern, step sequencer và routing (0.6.0)

37 tools tổng cộng: 28 MIDI, 9 Piano Roll. Server/controller đều 0.6.0;
protocol vẫn 1. Đã thử trên FL Studio 26.1.7.5654/API 45. Tất cả thao tác ghi D
yêu cầu stopped, Record off, `safeToEdit()`; không tự thay đổi transport.
API được đối chiếu từ [manual Image-Line](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/midi_scripting.htm).

## Tools mới

| Tools | Phạm vi và kết quả |
|---|---|
| `fl_read_target(scope,index)` | Tên, màu raw/RGB, routing channel hoặc metadata pattern, token |
| `fl_rename_target`, `fl_color_target` | Channel/mixer/pattern; đọc lại sau ghi, receipt |
| `fl_read_solo_bank`, `fl_solo_target` | Channel/insert; snapshot cả bank, receipt khôi phục mute/solo |
| `fl_route_channel` | Channel toàn cục → Master/insert đang tồn tại, receipt |
| `fl_read_mixer_route`, `fl_connect_mixer_route` | Send insert → Master/insert; topology token, chặn vòng feedback, receipt |
| `fl_read_steps`, `fl_write_steps` | Cửa sổ boolean grid của channel trong pattern đang chọn, receipt |
| `fl_select_pattern` | Chọn slot theo tên và current index expected |
| `fl_create_pattern` | Đặt tên slot mặc định trống đã đọc; receipt chỉ khôi phục metadata |
| `fl_clone_pattern` | Clone native vào slot mặc định khác; API >=43, chưa tự xác minh nội dung |
| `fl_open_piano` | Chọn pattern/channel và mở Piano Roll bằng API; không chạy script |

Mỗi nhóm được capability-gate bằng API version và callable thực có. D hiện yêu cầu
API >=38; clone >=43. Channel/mixer index bắt đầu 0 (Master=0); pattern bắt đầu 1.
Mixer luôn đếm runtime, gồm insert thêm bằng nút +; không cố định 16.

## Read → write → read → restore

1. Đọc đúng scope/index; dùng `token` vừa trả, không tự dựng token.
2. Gửi setter với `expected_token` và các trường schema yêu cầu.
3. Controller ghi một lần, kiểm tra trong `OnIdle` tối đa 750 ms. Chỉ khi đọc lại
   khớp mới có `verified=true` và `edit_id`. No-op trả `changed=false`, ID null.
4. Đọc độc lập để xác nhận. Gửi `fl_revert_edit(edit_id)` nếu cần khôi phục.

Token SHA-256 gắn snapshot, phiên controller và project-load epoch; không phải
authentication hoặc ID ổn định qua reorder. Receipt dùng chung bộ nhớ C1 tối đa
32 mục, mất khi reload/load project. Receipt D bị tiêu thụ sau restore, không tạo
receipt đảo ngược mới. Restore chỉ chạy khi snapshot liên quan còn khớp hoàn toàn.
Nếu timeout/verification_failed, đọc lại trước khi xử lý; không retry setter tự động.
Lỗi không hứa rollback nếu host đã ghi một phần. Giữ project thử đã lưu để phục hồi.

Ví dụ đổi tên channel 2: gọi `fl_read_target` với `{"scope":"channel","index":2}`,
rồi gọi `fl_rename_target`:

```json
{"scope":"channel","index":2,"name":"D Lead","expected_token":"TOKEN_FROM_READ"}
```

Tên 1–80 ký tự, không control character. Màu là số nguyên RGB, từng thành phần
ít nhất 20. Đây là palette bảo thủ sau khi FL thật đổi thành phần 0 thành 20;
không suy ra mọi màu/host đều lượng tử hoá giống nhau. Receipt giữ màu raw có dấu
để khôi phục chính xác. Reply MIDI tối đa 1024 bytes; tên Unicode quá dài có thể
làm snapshot vượt budget. Setter D preflight reply và từ chối trước ghi khi quá lớn.

## Giới hạn từng thao tác

- Solo chỉ bắt đầu từ bank chưa có solo, không solo Master. Tối đa 64 mục gồm
  Master. Public read trả `muted_indices`, `solo_indices`, count và token. Sau
  unsolo, restore đặt lại toàn bộ mute bank đã chụp; đổi tay xen giữa sẽ chặn restore.
- Channel route kiểm tra tên mixer đích và snapshot channel. Không tạo channel,
  insert, audio input/output hay sidechain mới trong D.
- Mixer send chỉ kết nối route thường mới hoặc chỉnh level 0..1 của route đang có;
  không thay mode route đang có. Duyệt topology tối đa 64 mixer mục để từ chối chu
  trình, không hỗ trợ source Master/self. FL ném lỗi khi đọc level route chưa có:
  `level=null` trong trạng thái inactive. Restore route mới chỉ ngắt route, không
  hứa khôi phục một hidden inactive level mà API không đọc được. Không có tool
  ngắt tuỳ ý route có sẵn hoặc chọn sidechain; không thao tác graph ngoài giới hạn.
- Steps: 1–64 boolean, start 0..63; cửa sổ phải trong native pattern length và
  pattern phải đang chọn. Chỉ ghi khi `isGridBitAssigned` true, không tự chuyển
  Piano Roll thành steps. Snapshot/restore chỉ bảo vệ grid bits, không các thuộc
  tính note khác. `length_raw` giữ giá trị host, không suy ra đơn vị beats từ số này.
- Create là đặt tên slot `isPatternDefault` còn true; không thêm bộ nhớ slot hoặc
  xoá notes khi undo. Sau thêm notes, dùng receipt notes riêng hoặc reload bản sao.
- Clone yêu cầu token source/destination mới, source không mặc định, destination
  mặc định khác source. Trả `content_verified=false`, `edit_id=null`,
  `verification_scope=native_clone_requested_metadata_only`. Phải đọc steps/notes
  từng channel để kiểm chứng; MIDI API không đọc đủ mọi loại pattern event. Không
  cung cấp destructive clone undo. Live fixture D đã kiểm tra riêng 3 channel.
- Open Piano dùng `getRecEventId + REC_Chan_PianoRoll`, `openEventEditor`, rồi
  `showWindow/setFocused`: host có thể toggle editor khi đã mở. `piano_visible`
  và selected channel là quan sát MIDI; `target_machine_verified=false` vẫn giữ.
  Người/agent phải đối chiếu project/pattern/title và stopped/Record off trước
  Tools → FL MCP C2. Tiếp tục luồng C3 read/write/collect/verify; chưa headless.

## CLI và kiểm thử trên project sao chép

Nâng controller, giữ cấu hình MIDI rồi Reload script trong FL:

```powershell
.\scripts\Install.ps1 -ForceController -SkipPiano
```

`-SkipPiano` giữ handshake và script C3 đã có. Máy mới xem README để cài cả hai.
Khởi động lại MCP client để nhận 37 tools. CLI nhận đúng args JSON của operation:

```powershell
.\scripts\Workflow-Assist.ps1 -Operation read_target -JsonFile .\read-target.json
.\.venv\Scripts\python.exe scripts\Smoke-Workflow.py --output .local\d-read.json
.\.venv\Scripts\python.exe scripts\Smoke-Workflow.py --writes --output .local\d-smoke.json
```

Smoke mặc định theo fixture B/C/D: 3 channel, insert17, pattern7 đang chọn,
slot8 mặc định. `--writes` đổi/đọc/restore tên, màu, solo, routing, 3 grid windows,
create slot. Luôn đọc report `cleanup_errors`. Chỉ dùng `--clone --writes` trên
bản sao đã lưu: nó để lại clone, cần đọc nội dung và reload project để rollback.
Đổi fixture bằng các cờ `--channel`, `--mixer`, `--pattern`, `--empty-pattern`.

Biên bản host thật và các phần chưa thử: [VALIDATION.md](VALIDATION.md).
