# Piano Roll C3 — server 0.6.0

Đọc, thêm, sửa, xoá nốt và khôi phục theo receipt qua API công khai của Image-Line.
Đã kiểm thử trên FL Studio **26.1.7.5654/API 45**, Windows, PPQ 96, nhịp 4/4.
File mode nhận kết quả trực tiếp từ FL, giới hạn **512 nốt trong toàn score**;
đã thử thật 64 nốt, mốc 512 có unit tests. Có **37 tools**: 28 MIDI và 9 Piano Roll.
Việc chạy script và xác nhận đúng cửa sổ vẫn cần UI.

## API và cơ chế kết nối

[API Piano Roll chính thức](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/pianoroll_scripting_api.htm)
cung cấp score, Note, getNote/addNote/deleteNote, thuộc tính nốt có thể sửa,
ScriptDialog và Utils.log/ShowMessage. Script chạy từ
[Piano Roll Tools](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/pianoroll_menu.htm).
Đã đối chiếu reference đi kèm bản FL cài tại máy và thử trên project riêng.

MIDI runtime không import được flpianoroll; Piano Roll runtime không import được
channels, patterns, transport, general. C2 từng có probe ghi ra ngoài thư mục
script bị SystemError; kết quả đó không chứng minh mọi file I/O đều bị cấm.
C3 đã đọc và ghi thành công **tệp JSON tạo sẵn trong thư mục Piano roll scripts**.
Đây là kết quả trên host/path đã thử, chưa phải cam kết tương thích mọi môi trường.
Không đổi quyền/security setting, không private API, decompile hay sửa binary/FLP.

Chọn bằng `FL_MCP_PIANO_RESULTS`:

| Chế độ | Kết quả | Giới hạn score | Bằng chứng |
|---|---|---|---|
| `file` | FL ghi tệp riêng; `fl_piano_collect_result` đọc trực tiếp | 512 | `verification_source=fl_file` |
| `dialog` (mặc định khi cài mới) | Chuyển nguyên JSON quan sát trong FL vào `fl_piano_accept_result` | 8 | `verification_source=assisted_ui` |

File mode dùng duy nhất `FL-MCP-C-result.json` do installer sở hữu trong thư mục
script. Không có hàng đợi theo dõi ngầm, tham số Python hoặc đường dẫn ghi tuỳ ý.
Mỗi job có UUID; script phải ghi claim executing trước khi sửa score. Chạy lại cùng
job sẽ bỏ qua, kể cả khi đã undo score về trước. Không cam kết exactly-once qua
mất điện, sửa tệp bên ngoài hoặc nhiều FL instance. Đây là IPC cục bộ tin cậy;
UUID dùng tương quan, không phải xác thực bảo mật.

Chưa có API đã xác minh để tự khởi chạy script, lấy ID project/pattern/channel
hoặc kiểm tra transport trong Piano Roll. Mọi chế độ đều:

- Prepare trả `executed=false`; chưa có thay đổi trong DAW.
- Người dùng/agent có computer use kiểm tra project, pattern, channel, stopped,
  Record off rồi chạy **Tools > FL MCP C2** (giữ tên menu cũ để tương thích).
- Ghi cần checkbox **Confirm checks**, mặc định tắt và không nhớ lần trước.
- Ctrl+Alt+Y chỉ dùng khi script cuối đúng là FL MCP C2.
- `target_machine_verified=false`, kể cả khi kết quả đọc trực tiếp từ FL.

Preflight MIDI kiểm tra stopped/Record off lúc chuẩn bị, không giữ khoá transport
suốt quá trình chạy UI. Hai score giống nhau trên hai target vẫn cần kiểm tra cửa
sổ bằng mắt. Không dùng cùng controller khác đang thay đổi score/transport.

## Cài hoặc nâng từ C2

Từ repo, để dùng file mode trên host này:

```powershell
.\scripts\Install.ps1 -PianoResults file
.\scripts\Piano-Assist.ps1 -Action status
```

Installer nâng package, giữ cổng/config cũ nếu terminal không ghi đè và cài script
idle. MIDI controller D **0.6.0**, protocol **1**. Khởi động lại MCP trong client,
giữ `FL_MCP_PIANO_RESULTS=file` trong entry mới. Hoàn thành hoặc đóng dialog FL rồi
cancel job đang chờ trước khi đổi mode.

Script mặc định tại Documents\Image-Line\FL Studio\Settings\Piano roll scripts.
User data folder khác dùng -PianoRoot hoặc FL_MCP_PIANO_ROOT trỏ tới đúng
Settings\Piano roll scripts. Tệp không thuộc manifest/bị sửa thủ công được giữ lại
và báo lỗi. Không sửa script factory/CodexAgent.

File mode yêu cầu **read → chạy script → collect thành công trước lần ghi đầu**;
`fl_piano_status.file_channel_verified=true` mới cho ghi. Cài lại idle script đặt
lại cờ để kiểm tra kênh trên host. Nếu không dùng được file, giữ dialog mode;
không thay đổi quyền hệ thống để ép chạy. Status installed chỉ xác nhận tồn tại
script, không thay cho read/collect handshake.

FL_MCP_PIANO_STATE mặc định %LOCALAPPDATA%\FLStudioMCPPhaseA\piano: tối đa 32
snapshot, 32 receipt, 8 incident. Chứa nốt/nhãn target cục bộ; log chỉ ghi ID/action/
status. Process chung script phải chung state directory. File lock theo thư mục
script chặn prepare đồng thời. Không hỗ trợ nhiều FL instance. Uninstall-piano
gỡ tệp thuộc manifest, giữ state và các tệp khác.

## Luồng MCP trong file mode

1. `fl_piano_prepare_read(target_label="project / pattern / channel")`.
2. Kiểm tra UI, chạy Tools > FL MCP C2; `fl_piano_collect_result(job_id)` trả
   accepted với snapshot_id và score thực tế.
3. Chuẩn bị một trong: `fl_piano_prepare_append(snapshot_id, notes)`,
   `fl_piano_prepare_edit(snapshot_id, changes)`,
   `fl_piano_prepare_delete(snapshot_id, note_indices)` hoặc
   `fl_piano_prepare_restore(edit_id)`.
4. Chạy script, đối chiếu cửa sổ/transport, tick Confirm checks rồi Accept.
   Collect ID thao tác trả **awaiting_verification và job_id mới**; chưa có receipt,
   script nay là lượt read độc lập.
5. Giữ đúng Piano Roll, chạy script lần nữa rồi collect bằng **ID mới**. Chỉ khi
   score sau commit khớp kế hoạch mới accepted, post_commit_verified=true và có
   edit_id nếu đã đổi. Restore tiêu thụ receipt cũ, không tạo receipt restore mới.
   No-op edit trả changed=false, edit_id=null.

Read đơn thuần có post_commit_verified=false vì không có lần ghi trước đó.
Không chuẩn bị job mới khi còn pending verify. Dialog mode cũng cần hai lần chạy,
mỗi lần accept_result với JSON quan sát từ FL. File mode từ chối accept_result.

## Schema và index

Append:

```json
[{"pitch":60,"time_ticks":0,"length_ticks":96,"velocity":0.5,"pan":0.25,"color":3,"muted":false}]
```

Edit chỉ nêu các thuộc tính cần đổi:

```json
[{"note_index":0,"pitch":64,"time_ticks":192,"length_ticks":72,"velocity":0.8,"pan":0.37,"color":5,"muted":false}]
```

Delete: note_indices=[0,2]. Index là **ordinal từ 0 trong score.notes của snapshot**,
không phải native index của FL hay thứ tự thời gian. Rows sắp xếp theo toàn tuple,
pitch trước time. Luôn lấy snapshot mới sau thay đổi. Mỗi index chỉ xuất hiện một
lần. Edit cần ít nhất một thuộc tính ngoài note_index.

Time/length là **ticks trong pattern**, dùng PPQ snapshot, không phải giây/beat.
Time >=0, length ghi mới >=1, time+length <=2147483647. Pitch ghi mới 0..127;
velocity/pan Piano Roll **0..1** (khác pan channel/mixer -1..1), color 0..15,
muted boolean. Append mặc định velocity/pan/color/muted =0.8/0.5/0/false.
Không nhận bool thay int, chuỗi thay số, null, NaN/Infinity, trường thừa hay Python.
Nốt cũ pitch tới 131/step length 0 được giữ khi chỉ sửa thuộc tính khác.

Score gồm ppq, sig=[numerator,denominator], notes với đủ 16 thuộc tính:

```text
number,time,length,group,pan,velocity,release,color,fcut,fres,pitchofs,
slide,porta,muted,selected,repeats
```

Host đã thử commit velocity/pan theo bước **1/128**: .8 → .796875, .37 → .367188;
cutoff/resonance theo **1/255**: .5 → .501961. Snapshot chuẩn hoá cùng biểu diễn,
làm tròn 6 chữ số. normalized_added_note_rows cho biết rows append sau chuẩn hoá.
Edit chỉ đặt trường đổi, không clear/rebuild score. Restore dùng kế hoạch ngược,
xoá index giảm dần, giữ số bản trùng. Nốt đã xoá được tạo lại từ 16 thuộc tính;
không bảo đảm danh tính nội bộ từng bản trùng.

## CLI tương đương

Wrapper tải env từ .local\mcp.config.json; CLI trực tiếp dùng env terminal.

```powershell
.\scripts\Piano-Assist.ps1 -Action read -TargetLabel 'fixture / pattern 7 / B Kick'
# Chạy Tools > FL MCP C2 trong FL.
.\scripts\Piano-Assist.ps1 -Action collect -JobId '<read_job_id>'
.\scripts\Piano-Assist.ps1 -Action append -SnapshotId '<snapshot_id>' -JsonFile '.local\notes.json'
# Chạy script và xác nhận trong FL.
.\scripts\Piano-Assist.ps1 -Action collect -JobId '<append_job_id>'
# Nhận verify_job_id, chạy script read thêm lần nữa.
.\scripts\Piano-Assist.ps1 -Action collect -JobId '<verify_job_id>'
.\scripts\Piano-Assist.ps1 -Action edit -SnapshotId '<new_snapshot_id>' -JsonFile '.local\changes.json'
# Delete nhận file JSON [0,2]. Restore nhận receipt sau verify thành công.
.\scripts\Piano-Assist.ps1 -Action restore -EditId '<edit_id>'
```

File đầu vào append/edit/delete <=1 MiB. Collect chỉ đọc tệp cố định thuộc installer.

## Lỗi và gián đoạn

Job hết hạn sau 300 giây, kiểm tra cả trước/sau dialog; verification job có deadline
mới. Snapshot/timing khác, quá giới hạn, huỷ/không tick: không gọi API ghi.
Lỗi sau khi bắt đầu ghi có thể để lại thay đổi dở, outcome_unknown=true; không
retry setter/tự rollback. Verify khác kế hoạch không cấp receipt; giữ before/
observed trong incident để kiểm tra.

| Collect trả | Xử lý |
|---|---|
| awaiting_fl | Chưa claim; kiểm tra script/cửa sổ rồi chạy |
| executing | Có thể ở dialog hoặc bị ngắt; không chạy lại lệnh ghi |
| incomplete_result | Có thể FL đang ghi file; collect lại sau, không retry write |
| awaiting_verification | Chạy lượt read đã tạo, collect với ID mới |
| verification_failed / error có unknown | Kiểm tra score thật trước khi hồi phục |

Nếu FL ngắt khi executing/tệp hỏng, đóng mọi dialog/script FL đang chạy, cancel
pending rồi chuẩn bị read mới. Cancel chỉ thu hồi script trên đĩa, **không dừng
script đang chạy và không undo**. Không chuẩn bị job mới khi script cũ còn mở.

Guard gồm notes, PPQ, signature, không theo dõi marker/event automation. Receipt
Piano Roll khác C1, không tự mất khi load project; nhãn target không phải ID.
Sau load/reorder/change target luôn đọc mới và đối chiếu UI. Chưa nghiệm thu native
undo, 512 nốt trên FL thật, nhiều FL instance, host/PPQ khác, automation, replace
score, import/export MIDI hoặc tác động âm thanh plugin. Biên bản: [VALIDATION.md](VALIDATION.md).
