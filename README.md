# FL Studio 2026 MCP Server — 1.4.0 / I6

> **Dự án đã dừng ở I6 (v1.4.0).** Kho lưu mã nguồn, bộ kiểm thử, tài liệu và lịch sử OpenSpec.
> Các project FLP, bản thu WAV, plugin và cấu hình cá nhân được lưu riêng.
> Xem [hướng dẫn cài trên Windows](docs/WINDOWS_SETUP.md) và [kết quả thử nạp plugin](docs/PRESET_LOAD.md#nghiệm-thu).
> Bản này đã được thử trên một máy Windows. Việc nghiệm thu trên máy thứ hai vẫn còn bỏ ngỏ.

I6 nối kết quả tìm `.fst` với bước nạp qua giao diện trên bản sao project và
xác minh metadata qua MCP. Đã thử Serum 2 trên channel mới và ValhallaSupermassive
trong Mixer. [Hướng dẫn I6](docs/PRESET_LOAD.md)

I5 thêm `fl_search_plugins` theo cấu hình `FL_MCP_PLUGIN_DATABASE_ROOT`. Agent
có thể lọc nhạc cụ và hiệu ứng từ FL Plugin Database, lấy metadata và đường
dẫn preset khi FL tắt. [Hướng dẫn tìm plugin](docs/PLUGIN_CATALOG.md)

I4 thêm quy trình tùy chọn **Save As → mở lại bản sao → xuất và kiểm tra WAV**,
có checkpoint qua restart MCP. Đã thử đầu cuối trên FL thật và phục hồi sau
gián đoạn giữa kết quả Save As và ghi checkpoint. Bật I4 có 72 tools.
[Hướng dẫn I4](docs/DELIVERY_WORKFLOW.md)

I3 thêm backend UI **agent-desktop opt-in**: Save As bản sao, mở lại copy đã
collect và chọn đường dẫn WAV từ artifact job, có stage/read-back/submit riêng
và journal không replay sau gián đoạn. **64tools mặc định;69 khi bật UI**.
Save As/reopen/WAV handoff và MCP crash sau filename set đã thử trên FL thật.
Render settings/plugin selector vẫn cần thao tác trực quan. Regression543pass/1skip;
Python3.12.16. Hướng dẫn và giới hạn: [docs/DESKTOP_BACKEND.md](docs/DESKTOP_BACKEND.md).

I1 thêm **cầu nối file thử nghiệm**, installer/config riêng, benchmark và chặn
ghi tiếp khi kết quả chưa rõ. **MIDI vẫn là mặc định**: trên host này, file IPC
chưa loại bỏ phụ thuộc kích hoạt controller và đọc chậm hơn MIDI. Đã thử trực tiếp
FL26/API45, pan/restore, mất reply, client crash và restart FL với cùng MCP process.
Hướng dẫn, số đo và giới hạn: [docs/FILE_BRIDGE.md](docs/FILE_BRIDGE.md).
Windows sạch/máy thứ hai và ma trận live đầy đủ trên Python3.11/3.12 còn chờ;
I3 đã có unit/stdio/live file-dialog evidence trên Python3.12 của host hiện tại.

Workflow có giám sát, nghiệm thu trên ma trận host/target công bố; người dùng đã
nghe duyệt WAV H3. Hợp đồng **64tools** giữ nguyên. H3 có485tests đạt/1skip;
kết quả regression hiện hành ở [docs/VALIDATION.md](docs/VALIDATION.md).
Hợp đồng schemas,
acceptance gate và tiêu chí promote: [docs/RELEASE_CANDIDATE.md](docs/RELEASE_CANDIDATE.md).
Lịch sử thay đổi: [CHANGELOG.md](CHANGELOG.md).

Server MCP chạy trên Windows, dùng MIDI Controller Scripting công khai của Image-Line.
Đã kiểm thử xuyên suốt MCP stdio → loopMIDI → FL Studio **26.1.7.5654, API 45**:
đọc state, play/stop, tempo có phần thập phân, đọc channel/mixer/pattern và
chỉnh volume/pan/mute có kiểm tra đọc lại, khôi phục theo receipt.
Piano Roll đọc, thêm, sửa, xoá nốt và khôi phục qua receipt; file mode nhận kết quả
trực tiếp từ FL, giới hạn 512 nốt/score (đã thử thật 64, 512 có unit tests).
Vẫn cần người/agent có computer use chạy script và đối chiếu đúng Piano Roll,
stopped, Record off. Sau ghi phải chạy lượt đọc độc lập mới nhận receipt.
Giai đoạn D bổ sung pattern, steps, tên/màu/solo, routing và mở Piano Roll bằng API.
E thêm đọc plugin/parameter, ghi normalized value có guard/read-back/restore,
mở editor và đọc mixer peaks. Đã thử thật 3x Osc, Fruity Balance và demo ba nguồn âm.
F thêm đọc song/Playlist metadata, đổi Pattern/Song và seek có guard/restore;
jobs hỗ trợ Save As và xuất WAV qua UI, kiểm tra hash/PCM sau khi hoàn tất.
Đã lưu, mở lại bản sao có 9 ô nhịp và xuất WAV stereo 44,1 kHz/16-bit dài 15,43 giây.
G1 thêm plan16–32bars và journal begin/checkpoint/recover bền qua restart,
không tự thực thi hay retry lệnh DAW. Demo16bars có intro/main/variation/outro,
đã lưu/mở lại và xuất WAV32giây; nghe kiểm tra được theo dõi riêng.
G2 thêm đo LUFS/true peak/LRA trên WAV sở hữu, ghi engine version/hash và kiểm tra
file không đổi; profile render cut/leave qua UI, đã thử thật WAV32s/36,526s.
G3 thêm render selection có token/kỳ vọng duration, tail wrap và probe tương thích
chỉ đọc; đã thử selection8s và PCM24-bit. Người dùng đã nghe duyệt loop G3 riêng.
G4 thêm probe theo khoảng và thử parameter ghi/đọc/restore có tên explicit;
đã thử Serum2.1.5/Supermassive5.0 VST3, PPQ192 và tempo ramp120→160BPM.
H1 thêm chẩn đoán kết nối/reconnect chỉ đọc, giữ thông tin ghi chưa rõ kết quả,
nhả MIDI sau timeout/I/O và flush metadata trước atomic replace.
H2 thêm nhả MIDI có chủ đích, doctor, cấu hình có backup/rollback, bộ cài offline
có hash và gỡ các thành phần sở hữu. **64 tools, 474 tests đạt, 1 bỏ qua**.
Hướng dẫn cài/nâng/gỡ và giới hạn nghiệm thu: [docs/WINDOWS_SETUP.md](docs/WINDOWS_SETUP.md).
Kiểm thử mất reply, nhiều client, process crash/journal và FL thật của H1:
[docs/RELIABILITY.md](docs/RELIABILITY.md), biên bản H1 ở cuối tài liệu nghiệm thu.
C1 đã thử đủ sáu thao tác ghi/khôi phục trên channel,
insert mở rộng và Master; file mode đã cấu hình trên máy này.
Biên bản và giới hạn kiểm thử: [docs/VALIDATION.md](docs/VALIDATION.md).
Tools D, token/receipt, smoke scripts và các giới hạn:
[docs/WORKFLOW.md](docs/WORKFLOW.md).
Tools plugin, hướng dẫn thử và giới hạn identity/preset/audio:
[docs/PLUGINS.md](docs/PLUGINS.md).
Tools arrangement, quy trình Save As/export và giới hạn xác minh:
[docs/ARRANGEMENT.md](docs/ARRANGEMENT.md).
Plan, journal, phục hồi gián đoạn và quy trình demo:
[docs/SONG_WORKFLOW.md](docs/SONG_WORKFLOW.md).
Đo audio, cài bộ đo và render giữ đuôi: [docs/AUDIO_QUALITY.md](docs/AUDIO_QUALITY.md).
Selection, wrap và probe plugin: [docs/RENDER_PROFILES.md](docs/RENDER_PROFILES.md).
Ma trận VST3/PPQ/tempo, roundtrip và phạm vi1.0:
[docs/COMPATIBILITY.md](docs/COMPATIBILITY.md).

## Tools hiện có

| Tool MCP | Hành vi |
|---|---|
| `fl_capabilities()` | Hỏi bridge/API version và các operation thực có trên host |
| `fl_connection_status()` | Chẩn đoán local kể cả khi FL tắt; không gửi MIDI, không chứng minh đúng project |
| `fl_reconnect()` | Nhả/mở lại cổng của server và đọc capabilities/state; không retry ghi |
| `fl_disconnect()` | Nhả handles/lease của chính server trước khi đóng FL; giữ process MCP và thông tin ghi chưa rõ kết quả |
| `fl_read_state()` | Đọc playing, recording, pattern/song mode, vị trí chuẩn hóa, BPM |
| `fl_transport(action="play" hoặc "stop")` | Điều khiển playback; không bật recording |
| `fl_set_tempo(bpm)` | 10–522 BPM, chỉ khả dụng khi host có API >=38 và setter tương ứng |
| `fl_list_channels(start=0, limit=8)` | Channel toàn cục: tên, volume, pan, mute, mixer đích; API >=33 |
| `fl_list_mixer(start=0, limit=8)` | Master và insert đang có: tên, volume, pan, mute; API >=38 |
| `fl_list_patterns(start=0, limit=8)` | Pattern không còn mặc định và slot hiện tại; API >=23 |
| `fl_set_channel_volume/pan/mute(...)` | Đặt một thuộc tính của channel toàn cục; API >=33 |
| `fl_set_mixer_volume/pan/mute(...)` | Đặt một thuộc tính của Master/insert; API >=38 |
| `fl_revert_edit(edit_id)` | Khôi phục một thay đổi MCP khi tên/số mục/giá trị vẫn khớp |
| `fl_read_target`, `fl_rename_target`, `fl_color_target` | Metadata channel/mixer/pattern, token và receipt |
| `fl_read_solo_bank`, `fl_solo_target` | Solo channel/insert, khôi phục mute bank |
| `fl_route_channel` | Channel → mixer đang có, kiểm tra tên đích |
| `fl_read_mixer_route`, `fl_connect_mixer_route` | Send mixer, level, chặn vòng feedback |
| `fl_read_steps`, `fl_write_steps` | Grid bits trong pattern đang chọn, đọc lại/restore |
| `fl_select_pattern`, `fl_create_pattern`, `fl_clone_pattern` | Chọn/đặt tên slot/clone; clone cần đọc nội dung riêng |
| `fl_open_piano` | Mở đúng channel/pattern theo API; vẫn đối chiếu UI trước chạy script |
| `fl_read_plugin`, `fl_list_plugin_parameters`, `fl_read_plugin_parameter` | Metadata/parameter thật, phân trang và token |
| `fl_set_plugin_parameter` | Value 0..1, stopped/Record off, đọc lại và restore bằng receipt |
| `fl_open_plugin` | Mở editor qua API, đối chiếu cửa sổ qua UI |
| `fl_read_audio_levels` | Mixer peak L/R snapshot; kiểm tra file WAV dùng tools artifact |
| `fl_read_arrangement` | Mode, vị trí/độ dài song, PPQ, selection raw, title metadata và token |
| `fl_list_playlist_tracks(start=1, limit=8)` | Metadata trong phạm vi pilot 1–128; total=null, không đọc clips |
| `fl_set_playback_mode`, `fl_set_song_position` | Đặt mode/seek bằng token mới, stopped/Record off, đọc lại và receipt |
| `fl_prepare_project_copy`, `fl_collect_project_copy` | Cấp đường dẫn Save As mới; thu hash sau thao tác UI, chưa chứng minh nội dung FLP |
| `fl_prepare_render`, `fl_collect_render` | Cấp đường dẫn export mới; đo WAV PCM sau thao tác UI, trả tiêu chí đạt/chưa đạt |
| `fl_prepare_selection_render` | Path WAV cho selection hiện tại, token khớp và duration operator đối chiếu UI |
| `fl_audio_analysis_capabilities`, `fl_analyze_render` | Xác minh FFmpeg; đo LUFS/true peak/LRA, không đổi WAV hoặc nghe tự động |
| `fl_song_validate_plan`, `fl_song_create` | Validate plan nhạc; tạo journal với host thật, chưa thực thi |
| `fl_song_list`, `fl_song_status` | Tìm lại workflow và đọc plan/revision/pending sau restart |
| `fl_song_begin`, `fl_song_checkpoint`, `fl_song_recover` | Ghi bước đang chờ, kiểm tra bằng chứng, quan sát hoặc abandon; không retry DAW |
| `fl_piano_status()` | Trạng thái script/job, mode, handshake và giới hạn; không đọc score |
| `fl_piano_prepare_read(target_label)` | Tạo script đọc score hiện tại; chưa thực thi |
| `fl_piano_prepare_append(snapshot_id, notes)` | Tạo script thêm nốt có đối chiếu snapshot |
| `fl_piano_prepare_edit(snapshot_id, changes)` | Sửa pitch/time/length/velocity/pan/color/muted theo index snapshot |
| `fl_piano_prepare_delete(snapshot_id, note_indices)` | Xoá các nốt theo index snapshot |
| `fl_piano_prepare_restore(edit_id)` | Khôi phục lần append/edit/delete đã xác minh |
| `fl_piano_collect_result(job_id)` | File mode: đọc kết quả FL; sau ghi tạo job read xác minh riêng |
| `fl_piano_accept_result(job_id, result_json)` | Dialog mode: kiểm tra JSON quan sát từ FL; cùng luồng verify hai bước |
| `fl_piano_cancel(job_id)` | Thu hồi script đang chờ; không undo một script đã chạy |

Đọc state chỉ là một snapshot transport/tempo, không phải toàn bộ project.
Kết quả tempo gồm giá trị yêu cầu và giá trị đọc lại. Không có raw Python, arbitrary
API calls hay tự nạp plugin/preset. Đặt clips, Save As và export cần người/agent
có computer use thao tác và đối chiếu UI; prepare không tự thực thi. MIDI controller không
truy cập được `flpianoroll`; Piano Roll dùng runtime `.pyscript` riêng theo API chính thức.
Hướng dẫn và các giới hạn quan trọng: [docs/PIANO_ROLL.md](docs/PIANO_ROLL.md).

Các tool danh sách A–E nhận `start` là offset từ 0, `limit` là số nguyên 1–16.
Riêng Playlist F dùng native index `start=1..128`, không suy ra tổng số track.
Luôn đọc tiếp từ `next_start` tới khi null: bridge có thể trả ít dòng hơn yêu cầu
để giới hạn trang phản hồi ở 1024 bytes. Tên được giữ nguyên; một mục quá lớn
trả lỗi rõ ràng. Channel/mixer index bắt đầu 0; pattern index bắt đầu 1.
Pattern index có thể cách quãng: `start=1` là mục thứ hai, có thể ở slot 3 hoặc 7.
Pattern trống đã đổi tên/màu vẫn được liệt kê; slot mặc định trống được bỏ qua.
Số mixer insert được đọc lại mỗi request và tự tăng khi người dùng bấm **+**;
không cố định 16. Không đưa utility track vào danh sách insert.

## Chỉnh sửa C1

Có **64 tools**: 38 MIDI, 9 Piano Roll, 7 artifact/audio, 7 plan/journal và 3 connection.
Sáu tool setter C1 đều nhận `index`, `value`,
`expected_name`, `expected_value`; hai trường expected lấy từ inventory vừa đọc.
Volume là giá trị chuẩn hóa **0..1**, pan **-1..1**, mute là **boolean** (không toggle).
Tên phải khớp toàn bộ, kể cả dấu tiếng Việt. C1 yêu cầu FL stopped, Record tắt và
`safeToEdit()` cho phép; không tự dừng hoặc bật/tắt Record để thực hiện lệnh.

Ví dụ trên fixture (channel toàn cục index 2):

```json
{"index":2,"value":0.5,"expected_name":"B Lead - Giai điệu","expected_value":0.75}
```

Gửi cho `fl_set_channel_volume`. Thành công trả `previous_value`, `requested_value`,
`observed_value`, `verified=true`, `changed` và `edit_id`. Gửi ID đó cho
`fl_revert_edit` để khôi phục riêng volume; thao tác khôi phục cũng có đọc lại.
Nếu đã bằng giá trị yêu cầu thì không gọi setter, `changed=false`, `edit_id=null`.

Một số trạng thái mixer cập nhật sau callback hiện tại. Controller xác nhận trong
`OnIdle` tối đa 750 ms, giới hạn thêm bởi deadline request; không sleep trong FL
và không gửi lại setter. Khi chưa xác nhận xong, thao tác ghi khác nhận `busy`.
Xem capability `edit_policy.deferred_readback=true` sau khi nạp controller thật.

`fl_revert_edit` dùng bộ nhớ tối đa 32 thay đổi thành công gần nhất (gồm lần
khôi phục), mất khi reload controller/đóng FL/load project. Nó kiểm tra tên, tổng số
mục và giá trị hiện tại trước khi sửa. Đây là khôi phục thuộc tính của MCP; chưa
cam kết native undo của FL. Tên trùng nhau không phải ID ổn định qua reorder/project.
Chi tiết và ví dụ CLI: [docs/EDITING.md](docs/EDITING.md).

## Kiến trúc

```mermaid
flowchart LR
    Agent[Agent / MCP client] <-->|stdio| Server[Python MCP server]
    Server -->|Requests: SysEx| FL[FL MIDI controller script]
    FL -->|Responses: SysEx| Server
    FL <-->|documented API| DAW[FL Studio]
    Server -->|generate bounded script| PR[Piano Roll .pyscript]
    Operator[User / agent with computer use] -->|run Tools and confirm target| PR
    PR -->|owned JSON result file| Server
    PR -.->|dialog fallback| Operator
    Operator -.->|accept observed JSON in dialog mode| Server
    Server -->|reserve paths and inspect files| Jobs[Artifact jobs]
    Operator -->|Save As and WAV export in FL| Jobs
```

Hai mũi tên MIDI dùng **hai cáp loopMIDI khác nhau**. Controller là một file độc lập,
không cài pip vào Python nhúng của FL. Protocol dùng JSON ASCII 7-bit, UUID, deadline,
cache 64 request, giới hạn frame, khóa process theo cổng phản hồi và không tự retry.
Chi tiết: [docs/PROTOCOL.md](docs/PROTOCOL.md).

## Cài trên Windows

Yêu cầu: Windows x64, FL Studio có MIDI Scripting, Python **3.10–3.12** và loopMIDI.
Python mặc định 3.14 trên máy khảo sát chưa có wheel Windows cho python-rtmidi 1.5.8.
Không cần REA, decompiler hoặc reverse engineering để chạy A.

Từ thư mục repo, chạy PowerShell:

```powershell
.\scripts\Install.ps1
```

Nếu PowerShell chặn script, có thể chạy riêng script này bằng:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\Install.ps1
```

Script chọn Python 3.12/3.11/3.10 đã cài trong thư mục chuẩn của người dùng;
đường dẫn khác truyền bằng `-Python 'C:\path\python.exe'`. Nó tạo `.venv`, cài
`requirements.lock` và package không editable, copy controller vào thư mục riêng
`FLMCPPhaseA`, cài script Piano Roll idle `FL MCP C2.pyscript`, rồi sinh
`.local\mcp.config.json`. Khi nâng cấp giữ biến cổng có sẵn nếu terminal không ghi đè.
Lock gồm runtime và dev tools,
đã resolve trên Windows/Python 3.10; chưa chứng nhận các môi trường khác.

FL cho phép chuyển User data folder. Nếu đã đổi, truyền **Settings\Hardware của
User data folder thực tế**, ví dụ:

```powershell
.\scripts\Install.ps1 -HardwareRoot 'D:\FL User Data\Settings\Hardware'
```

`-SkipController -SkipPiano` chỉ cài server. `-PianoRoot` chỉ rõ thư mục
`Settings\Piano roll scripts` khi User data đã chuyển. Nếu controller đích khác nội dung, installer từ
chối thay thế; `-ForceController` lưu bản `.bak` rồi cập nhật. Thư mục `CodexAgent`
hiện có không bị sửa. Không cần quyền Administrator.

Máy đã cấu hình A–E có thể nâng bằng lệnh dưới. MIDI controller lên **0.8.0**,
protocol giữ 1. Installer giữ cổng đã cấu hình, không sửa script CodexAgent.

```powershell
.\scripts\Install.ps1 -ForceController -PianoResults file
```

File mode dùng JSON tạo sẵn trong thư mục Piano roll scripts, đã kiểm thử trên host
này; phải hoàn tất read → chạy script → collect trước lần ghi đầu. Máy khác chưa
xác minh file I/O có thể giữ mặc định `dialog` với giới hạn 8 nốt. Sau khi nâng,
Reload controller trong FL nếu vừa cập nhật script, khởi động lại MCP trong client
để nhận đủ **64 tools**. Bản1.0.0 giữ controller0.8.0/protocol1 của H2.
Luồng read/write/verify, schema edit/delete và khôi phục: [docs/PIANO_ROLL.md](docs/PIANO_ROLL.md).

Installer H2 giữ các root đã cấu hình; profile mới dùng `.local\data\artifacts`,
`songs`, `piano`, `logs`, hoặc root truyền bằng `-DataRoot`. Khi sinh config bằng CLI,
mặc định là `%LOCALAPPDATA%\FLStudioMCPPhaseA\artifacts`; muốn giữ đầu ra ở ổ M,
đặt `$env:FL_MCP_ARTIFACT_ROOT = Join-Path $PWD '.local\artifacts'` trước lệnh `config`.
Entry client hiện có chỉ nhận biến mới sau khi cập nhật env từ JSON và restart.
G1 thêm `FL_MCP_SONG_ROOT`; CLI config mặc
định `%LOCALAPPDATA%\FLStudioMCPPhaseA\songs`. Local config trên máy nghiệm thu
đã trỏ cả journal và artifact sang ổ M. Entry Codex hiện có cũng đã đồng bộ hai root,
giữ MIDI/Piano env và có backup cấu hình riêng; restart client để áp dụng.

## Nối FL Studio với MIDI

1. Mở loopMIDI và tạo hai cáp: **FL MCP Requests** và **FL MCP Responses**.
   Giữ loopMIDI chạy.
2. Mở FL Studio → Options → MIDI settings. Ở **Input**, bật cáp Requests,
   chọn Controller type **FL MCP Phase A (user)**.
3. Đặt Port number của input Requests thành một số chưa dùng, ví dụ 102.
4. Ở **Output**, chọn cáp Responses và đặt **cùng Port number 102**.
   Input Responses không bật. Output Requests phải khác102. Trên máy nghiệm thu,
   `---` trở lại102 sau restart; đặt riêng Requests output101 (port chưa dùng)
   giữ đúng qua hai lượt đóng/mở thủ công và reconnect. Máy khác chọn port chưa dùng.
5. View → Script output: cần thấy `FL MCP Phase A 0.8.0 ready; API ...; OnIdle read-back True`, không có
   lỗi import/compile. Dùng Reload sau khi cập nhật controller. Tên controller/thư mục
   `FLMCPPhaseA` được giữ để tương thích cấu hình đã cài.
6. Liệt kê tên MIDI mà server thực sự thấy:

```powershell
.\.venv\Scripts\python.exe -m flstudio_mcp ports
```

Tên RtMidi Windows có thể có số ở cuối. **Copy đúng toàn bộ tên**, không đoán số
hay dùng substring. Request lấy từ `outputs`, response lấy từ `inputs`:

```powershell
$env:FL_MCP_REQUEST_PORT = 'COPY_EXACT_REQUEST_OUTPUT_NAME'
$env:FL_MCP_RESPONSE_PORT = 'COPY_EXACT_RESPONSE_INPUT_NAME'
.\.venv\Scripts\python.exe -m flstudio_mcp doctor --live
```

Hai giá trị trên là placeholder cần thay bằng kết quả `ports`.
`live_verified: true` mới xác nhận handshake và đọc state từ FL.
Port number trong FL dùng để ghép script/output; khác với suffix chỉ số trong tên RtMidi.

## Cấu hình MCP client

Sau khi đặt hai biến môi trường chính xác trong terminal ở trên, sinh lại cấu hình:

```powershell
$taskConfig = & .\.venv\Scripts\python.exe -m flstudio_mcp config
[IO.File]::WriteAllText((Join-Path $PWD '.local\mcp.config.json'), ($taskConfig -join "`n"))
```

Ghép entry `mcpServers.flstudio-phase-a` trong JSON vào client hỗ trợ stdio.
Cấu hình chứa đường dẫn Python tuyệt đối và các biến cổng, chạy được khi working
directory của client khác repo. Không ghi đè file cấu hình client hiện có.
Nếu client dùng định dạng riêng, giữ nguyên command, args và env của entry này.
Không cần tự chạy thêm server khi client đã quản lý tiến trình stdio.

Codex dùng bảng TOML thay vì dán entry JSON. Có thể đăng ký bằng CLI từ config
đã sinh (không thay server khác). Cú pháp theo
[tài liệu MCP của OpenAI](https://learn.chatgpt.com/docs/extend/mcp?surface=cli):

```powershell
$taskEntry = (Get-Content -LiteralPath '.local\mcp.config.json' -Raw | ConvertFrom-Json).mcpServers.'flstudio-phase-a'
$taskMcpArgs = @('mcp', 'add', 'flstudio-phase-a')
foreach ($taskProperty in $taskEntry.env.PSObject.Properties) {
    $taskMcpArgs += @('--env', ($taskProperty.Name + '=' + [string]$taskProperty.Value))
}
$taskMcpArgs += @('--', $taskEntry.command)
$taskMcpArgs += $taskEntry.args
& codex @taskMcpArgs
codex mcp get flstudio-phase-a --json
```

Máy nghiệm thu đã đăng ký entry này với file mode và đường dẫn ổ M; cấu hình cũ
được bảo toàn. Khởi động lại client để nạp tools mới. Không chạy hai client/probe
cùng giữ cổng MIDI response; `bridge_in_use` báo xung đột đó.

Chạy trực tiếp để chẩn đoán:

```powershell
.\.venv\Scripts\python.exe -m flstudio_mcp probe capabilities
.\.venv\Scripts\python.exe -m flstudio_mcp probe state
.\.venv\Scripts\python.exe -m flstudio_mcp probe list_channels --start 0 --limit 8
.\.venv\Scripts\python.exe -m flstudio_mcp probe list_mixer --start 0 --limit 8
.\.venv\Scripts\python.exe -m flstudio_mcp probe list_patterns --start 0 --limit 8
.\.venv\Scripts\python.exe -m flstudio_mcp probe set_tempo --bpm 123.5
.\.venv\Scripts\python.exe -m flstudio_mcp probe play
.\.venv\Scripts\python.exe -m flstudio_mcp probe stop
```

Chỉ một tiến trình được giữ cổng response cùng lúc: dừng MCP client trước khi chạy
`probe`, `doctor --live` hoặc `Smoke-Live.py`, nếu gặp `bridge_in_use`.

## Kiểm thử

```powershell
.\scripts\Test.ps1
.\.venv\Scripts\python.exe -m pip check
```

Tests không sửa project đang mở. MCP integration tests tạo subprocess thật và dùng
SDK client để initialize/list tools/call tools. Backend mô phỏng luôn gắn
`"backend": "simulation"`; production không tự fallback sang mô phỏng.
Thử MCP client khi chưa cấu hình FL: sinh config bằng `config --simulate`.

Khi FL đang chạy và đã map cổng, kiểm thử read-only xuyên suốt MCP → MIDI → FL:

```powershell
.\.venv\Scripts\python.exe scripts\Smoke-Live.py
.\.venv\Scripts\python.exe scripts\Smoke-Live.py --inspect
```

Fixture đã tạo tại `.local\fixtures\phase-b-validation.flp` có manifest đối chiếu
tên, index và thuộc tính. Khi mở đúng fixture này, chạy:

```powershell
.\.venv\Scripts\python.exe scripts\Smoke-Live.py --limit 1 --expect docs\fixtures\phase-b-expected.json
```

`fixture_verified=true` mới xác nhận khớp fixture; `inventory_verified` chỉ xác nhận
cấu trúc/phân trang hợp lệ. Cách tái tạo và phạm vi: [docs/fixtures/README.md](docs/fixtures/README.md).

Trên project thử nghiệm đang dừng, record tắt, tùy chọn sau kiểm tra đổi tempo,
play/stop rồi cố gắng khôi phục BPM. Project có thể bị đánh dấu thay đổi và playhead
có thể dịch chuyển; script không lưu project:

```powershell
.\.venv\Scripts\python.exe scripts\Smoke-Live.py --writes
```

Kiểm thử C1 trên bản sao `.local\fixtures\phase-c-validation.flp`, current pattern 7:

```powershell
.\.venv\Scripts\python.exe scripts\Smoke-Live.py --control-writes --channel-index 2 --mixer-index 17 --expect docs\fixtures\phase-b-expected.json
```

Lệnh sửa rồi khôi phục đủ sáu thuộc tính, thử no-op/conflict/index và guard khi đang
phát, cuối cùng đọc lại inventory. Cần `control_writes_verified=true`. Nó không lưu
project; các lỗi cleanup được báo để người chạy kiểm tra trước khi làm tiếp.

Kiểm thử riêng một cáp loopMIDI thật, chưa cần FL, bằng hai tên input/output của
**cùng cáp** (xem `--help`): `scripts\Test-MidiLoopback.py`. Kết quả này chỉ xác minh MIDI.

Kiểm thử F mặc định chỉ đọc metadata. Trên bản sao thử đã có Playlist, tùy chọn
`--writes --playback` thử mode/seek/restore và guard khi phát; không lưu hoặc export:

```powershell
.\.venv\Scripts\python.exe scripts\Smoke-Arrangement.py --output .local\f-smoke.json
.\.venv\Scripts\python.exe scripts\Smoke-Arrangement.py --writes --playback --output .local\f-smoke-writes.json
```

Luồng tạo bản sao và WAV mới, đường dẫn/TTL và tiêu chí PCM:
[docs/ARRANGEMENT.md](docs/ARRANGEMENT.md). Không dùng lại job ID cũ sau khi hết hạn.

## Logging và lỗi

Log CLI mặc định: `%LOCALAPPDATA%\FLStudioMCPPhaseA\logs\server-<PID>.log`,
mỗi process tối đa 1 MB +3 bản xoay vòng. Installer ghi root log vào config;
log của PID cũ được giữ để kiểm tra, chưa tự dọn theo tổng dung lượng.
stderr có log; stdout của `serve` chỉ chứa MCP. Có thể đổi bằng `FL_MCP_LOG_DIR`.
`FL_MCP_TIMEOUT` mặc định 3 giây, cho phép 0.1–10 giây.

| Lỗi | Cách xử lý |
|---|---|
| `port_missing` | Mở loopMIDI; chạy `ports`; sửa tên cổng chính xác trong config |
| `timeout` | Đọc connection status, kiểm tra mapping/Script output rồi reconnect chỉ đọc; không replay ghi |
| `unsupported` | Xem `fl_capabilities`; không dùng fallback phím tắt/hàm không có tài liệu |
| `busy` | FL trả safeToEdit=false; hoàn tất dialog/load rồi thử lại |
| `recording` | Tắt record trước khi gọi play |
| `bridge_in_use` | Dừng tiến trình MCP/probe đang giữ cổng; file lock tồn tại không đồng nghĩa đang bị giữ |
| `invalid_state` | Host trả state/BPM bất thường; xem biên bản API đã xác minh |
| `response_too_large` | Một mục hoặc metadata không vừa trang MIDI; không tự cắt tên |
| `invalid_index` | Index không còn trong danh sách hiện tại; đọc lại inventory |
| `conflict` | Tên/giá trị khác dữ liệu expected, hoặc số mục đã đổi khi khôi phục |
| `playing` | C1 cần playback dừng |
| `verification_failed` | Chưa xác nhận được kết quả ghi; đọc lại inventory trước khi sửa tiếp |
| `edit_not_found` | Receipt đã mất, bị loại khỏi 32 mục gần nhất hoặc đã dùng |
| `project_changed` | Load project hủy bước xác nhận đang chờ; đọc inventory project hiện tại |

**Timeout của lệnh ghi có kết quả chưa biết**: lệnh có thể đã chạy nhưng mất phản hồi.
Đọc state trước khi quyết định gửi lệnh mới. Cache request không phải đảm bảo exactly-once
qua restart. Đây là IPC cho một phiên Windows tin cậy, không phải endpoint mạng có xác thực.

## Gỡ controller và tiếp tục

H2 có `scripts\Uninstall.ps1 -ConfigPath ... -HardwareRoot ...` để gỡ package,
entry cấu hình và hai bridge sau kiểm tra ownership; giữ dữ liệu, log và backup.
Chi tiết, rollback và bước bỏ chọn controller trong FL: [docs/WINDOWS_SETUP.md](docs/WINDOWS_SETUP.md).

```powershell
.\.venv\Scripts\python.exe -m flstudio_mcp uninstall-controller
```

Nếu cài vào Hardware khác, truyền lại `--hardware-root`. Gỡ entry MCP trong client
và bỏ chọn controller trong FL. Uninstaller chỉ xóa script khớp manifest; giữ bản
backup/tệp khác và từ chối xóa script đã sửa.

Nguồn/API và quyết định chọn giải pháp: [docs/RESEARCH.md](docs/RESEARCH.md).
Các mốc nghiệm thu và phần còn lại của G/H: [docs/ROADMAP.md](docs/ROADMAP.md).
