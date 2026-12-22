# H1 — Kết nối, lỗi ghi và phục hồi (server 0.13.0)

**Cập nhật H2/server0.14.0:** có64tools, thêm `fl_disconnect()` để nhả chính
handles/lease trước FileExit, giữ MCP process và unknown writes. Mapping explicit
Requests output101/Responses output102 đã qua hai lượt restart thủ công không
remap; input Requests vẫn102. `---` của H1 đã được tái lập là không giữ trên host
này. Quy trình hiện hành và giới hạn: [WINDOWS_SETUP.md](WINDOWS_SETUP.md).

H1 thêm hai tool MCP phía server; tổng **63 tools**. Controller vẫn **0.8.0**,
protocol1 và các API FL đã xác minh trong G4. Không thêm opcode, API riêng, thao
tác tự đóng/mở FL, hoặc cơ chế gửi lại lệnh ghi.

## Chẩn đoán và reconnect

| Tool | Kết quả và giới hạn |
| --- | --- |
| `fl_connection_status()` | Không gửi MIDI. Trả ports/lease, lần gọi và lần ghi gần nhất, tối đa16 lần ghi chưa rõ kết quả và tổng số. Dùng được khi FL tắt. |
| `fl_reconnect()` | Đóng handle của chính server, nhả lease rồi đọc `capabilities` và `state`. Trả `available` và lỗi nếu có. Không ghi DAW, không chiếm lease từ process khác. |

`ports_open=true` chỉ nói server giữ handle. `last_success_at` là thời điểm lần
gọi thành công gần nhất; cả hai không chứng minh FL còn sống hoặc đúng project.
`available=true` của reconnect chỉ xác nhận hai lượt đọc tại thời điểm đó. Đọc
inventory/token mới và đối chiếu UI trước lần ghi tiếp theo.

Chẩn đoán không chứa args, score hoặc nội dung project. Các outcome:

- `not_sent`: chưa gọi driver send, gồm trường hợp mở cổng đã hết deadline.
- `response_received`: nhận đúng ID và result hợp lệ; giới hạn xác minh của từng
  tool vẫn áp dụng, ví dụ clone không xác nhận nội dung.
- `rejected`: lỗi trước setter đã biết như expired/busy/recording/playing.
- `unknown`: đã thử gửi lệnh ghi nhưng timeout, I/O hoặc phản hồi không xác nhận
  thành công. `conflict` cũng được phân loại thận trọng là unknown vì kiểm tra
  arrangement có thể phát hiện conflict **sau** setter. Điều này không khẳng định
  một lệnh bị guard đã thay đổi DAW.
- `read_failed`: lần đọc đã gửi nhưng không hoàn tất.

Timeout/invalid response/I/O đóng handle và nhả lease; lần gọi kế tiếp mở mới.
Không nhận reply trễ của ID cũ làm kết quả mới. Không gửi nếu deadline đã qua khi
mở cổng xong. Deadline giới hạn vòng chờ; lời gọi đồng bộ của driver/OS có thể
chặn lâu hơn, server không cưỡng ép kết thúc thread driver.

`uncertain_writes` không bị xoá bởi lần đọc/reconnect thành công, nhưng chỉ ở RAM
trong **process server hiện tại**; giữ16 mục mới nhất, tổng số vẫn tăng. Sau khi
server chết, dùng journal pending và bằng chứng lưu riêng. H1 không biến mọi tool
ghi thành một giao dịch bền vững hoặc cung cấp durable undo.

## Khi lệnh ghi timeout

1. Dừng chuỗi thao tác phụ thuộc; đọc `fl_connection_status`. Không replay request.
2. Khi FL sẵn sàng, gọi `fl_reconnect`; nếu `available=false`, kiểm tra ports,
   Script output và mapping bằng UI. Không đổi tên MIDI để tự chọn cổng gần giống.
3. Đọc lại đúng property/notes/steps/arrangement, stopped và Record off. Nếu không
   xác định được project/target, giữ pending và đối chiếu UI.
4. Nếu cần sửa/khôi phục, dùng giá trị/token vừa đọc để tạo **lệnh mới có guard**.
   Receipt chỉ dùng khi còn tồn tại và context vẫn khớp; sau project load/restart
   controller, receipt/token cũ bị vô hiệu.
5. Với song workflow, đọc `fl_song_list/status`; `fl_song_recover(observe)` chỉ đọc
   host và ghi một event quan sát, giữ pending, trả `retry_permitted=false`.
   Checkpoint bằng bằng chứng mới hoặc abandon. Không tự nhận một bước đã xong.

## MIDI mapping trên Windows

Trong lượt H1: input **FL MCP Requests** Enable, controller **FL MCP Phase A**,
port **102**; output **FL MCP Responses** port **102**. Output **FL MCP Requests**
để **chưa gán (`---`)**; input Responses không Enable. Chỉ một output được dùng
cho đường trả lời của controller. Các cổng/thiết bị khác giữ cấu hình riêng.

H1 phát hiện cả output Requests và Responses cùng102: sau restart, FL chọn
Requests làm output của script và MCP timeout dù các port vẫn hiện. Bỏ gán output
Requests đã khôi phục handshake. Đây là lỗi mapping quan sát trên host này, không
phải API để server đọc/tự sửa cấu hình FL. Xem biên bản H1 trong VALIDATION để
biết kết quả kiểm tra restart và trường hợp còn cần thao tác người dùng.

Mapping trùng đã **trở lại ở lần restart người dùng**; sửa lại qua UI mới handshake
đạt. Nguyên nhân cấu hình trở lại chưa xác định. Một lượt FL unload MIDI nhưng
không thoát cửa sổ cần người dùng đóng/mở lại; H1 không chứng nhận tự phục hồi
không giám sát. H2 đã xác minh workaround explicit101/102 và disconnect trước
thoát trong hai lượt có người thao tác; nguyên nhân nội bộ vẫn chưa xác định.
Hướng dẫn chung: [MIDI settings của Image-Line](https://www.image-line.com/fl-studio-learning/fl-studio-online-manual/html/envsettings_midi.htm).

Chỉ một server được giữ response port. `bridge_in_use` không cho phép server thứ
hai hút reply; đóng client đang giữ cổng. OS giải phóng lock khi process chết;
không xoá file lock để cưỡng ép giành cổng. File lock có thể còn sau khi process
thoát, điều đó không có nghĩa vẫn còn chủ sở hữu.

## Journal và file sau crash

Song journal, artifact manifest/analysis và metadata Piano Roll dùng cùng quy
trình: ghi temporary → flush → `os.fsync` → `os.replace`. Nếu flush/replace lỗi,
canonical trước đó được giữ. File mới chỉ được báo lưu sau khi replace hoàn tất.
Callers vẫn dùng resource lock và journal expected revision. JSON/schema cũ đọc
được; không migrate hoặc ghi lại journal cũ lúc khởi động.

Temporary còn lại sau crash không được tự promote. Canonical hỏng/checksum sai
thì fail closed; list báo entry không đọc được, không che các journal khác và
không viết vào FL. Sao lưu cả folder, giữ file hỏng/temporary để kiểm tra, chỉ
phục hồi một bản canonical đã kiểm tra checksum/history vào **root riêng** khi
các client đã đóng; đối chiếu project/bằng chứng trước khi tiếp tục. `recover`
không sửa JSON hỏng và không tạo lại receipt native đã mất.

Atomic replace/fsync này được thử với lỗi và process crash; **không bảo đảm**
directory entry trên Windows bền qua mất điện, thiết bị hỏng, network filesystem
hoặc phần mềm đồng bộ. Không tự backup toàn bộ FLP/sample; giữ bản Save As đã
thu thập hash và backup thông thường trước công việc. H1 không ghi đè nguồn đã
thu thập; bản dùng thử có đường dẫn riêng.

Việc thay từng file không phải giao dịch chung cho script/manifest/state Piano
Roll; kiểm tra ownership/job ID vẫn cần thiết nếu một thao tác bị gián đoạn.

## Probe chỉ đọc, có thể lặp lại

Từ root dự án, dùng đường dẫn report **mới**:

```powershell
.\.venv\Scripts\python.exe scripts\Probe-Connection.py `
  --config .local\mcp.config.json --report .local\connection-new.json
```

Thêm `--interactive` để giữ **cùng MCP server** qua lần đóng/mở FL trên project
thử đã lưu. Nhập từng JSON line và chờ kết quả trước dòng kế tiếp:

```json
{"command":"reconnect","label":"before-restart"}
{"command":"state","label":"FL-offline"}
{"command":"status","label":"offline-diagnostics"}
{"command":"reconnect","label":"after-restart"}
{"command":"arrangement","label":"project-reopened"}
{"command":"exit"}
```

Ngoài các command trên chỉ có `capabilities`; không nhận args DAW hay arbitrary
code. Report ghi cả MCP isError và result, flush từng bước, từ chối ghi đè report
có sẵn. `status=completed` chỉ nghĩa probe kết thúc; đánh giá từng `is_error` và
`available`. Probe không tự đóng/mở FL hoặc sửa mapping. Các test tự động:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_client.py tests\test_storage.py tests\test_song.py tests\test_mcp_stdio.py -q
```

Biên bản tách lỗi giả lập, fault injection với FL thật và quan sát UI thật ở
[VALIDATION.md](VALIDATION.md). Chưa suy rộng thành unplug phần cứng MIDI, mọi
driver/host/VST hoặc project lớn có nhiều plugin. REA không cần cho H1 hiện tại.
