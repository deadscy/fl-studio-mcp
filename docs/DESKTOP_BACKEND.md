# I3 — Backend UI tùy chọn / server1.1.0

Ngày13/11/2026. I3 tích hợp phần **Windows file dialog** đã xác minh của
agent-desktop1.2.0. MIDI vẫn đọc trạng thái/điều khiển nhạc; UI backend chỉ điền
và submit đường dẫn của artifact job sở hữu. Không có generic click, shell,
coordinate fallback hoặc tự chạy chuỗi thao tác khi kết quả chưa rõ.

**Mặc định64tools giữ nguyên.** Khi bật explicit có thêm5tools, tổng69. Agent
desktop không được cài tự động/bundled và không trở thành cầu nối MIDI mới.

## Kết quả probe trên host hiện tại

Windows11 x64, FL Studio26.1.7.5654/API45, externalPython3.12.16. Agent-desktop
native1.2.0/JSON2.6; repo local commit `b43ac4f6e892ef608f8851428613c4009f0e84c7`.
Native exe SHA256:
`d274667031322e50b9c2b1ab81c2ca46835d52cc932769a5c34bd4d481fd94c3`.

| Bề mặt | Quan sát | I3 hỗ trợ |
|---|---|---|
| Main FL/Mixer/Playlist | Full snapshot complete,0ref tương tác | Giữ public API/MIDI và assisted UI |
| Menu File | Menu surface bị WINDOW_NOT_FOUND | Mở bằng quan sát trực quan |
| Save As project | Windows dialog có filename1001/FileNameControlHost và FileTypeControlHost | Điền FLP path, đọc lại, submit một lần và collect |
| Save As từ Mixer focus | Cùng title nhưng filetype FST | Từ chối lưu project trước mọi action |
| Open project | Legacy controls filename1148 và filetype1136 | Mở lại đúng copy đã collect, hash không đổi |
| WAV filename | Modern Save As, Microsoft wave file (*.wav) | Điền/submit path của render job rồi handoff |
| Render settings | Full snapshot của chính dialog,0ref; chỉ thấy các khung | Đối chiếu trực quan và Start bên ngoài backend |
| Select effect plugin | Full snapshot,0ref tương tác | Chưa hỗ trợ chọn/nạp plugin qua UIA |

`complete=true` chỉ nói đã đọc hết cây ứng dụng cung cấp; không chứng minh các
knob, notes, clips hay nút render có semantic access. Không đổi port mapping,
không phân tích binary/FLP, không dùng REA hoặc private API.

## Bật backend

Server đã cài có thể chạy nguyên cấu hình64tools. Chỉ thêm các cờ sau khi muốn
dùng UI backend; cần **native .exe**, không dùng npm `.ps1`/`.cmd` wrapper:

```powershell
$ad = Join-Path $env:APPDATA 'npm\node_modules\agent-desktop\bin\agent-desktop-win32-x64.exe'
$sha = 'd274667031322e50b9c2b1ab81c2ca46835d52cc932769a5c34bd4d481fd94c3'
Get-FileHash -LiteralPath $ad -Algorithm SHA256
.\.venv\Scripts\python.exe -m flstudio_mcp --config-file '.local\mcp.config.json' serve `
  --desktop-executable $ad --desktop-sha256 $sha --desktop-state-root '.local\desktop'
```

Pin là hash đã đối chiếu của version1.2.0. Nếu file đổi, backend từ chối; kiểm
tra phiên bản mới bằng probe trước khi chấp nhận hash khác. Không tự cập nhật CLI.
Session cần interactive Windows desktop của người dùng; không hứa chạy trên
lock screen/service hoặc GUI khi thu nhỏ. Không bật hai server giữ cùng MIDI port.

Config mẫu đã tạo trên host tại `.local/mcp.desktop.config.json`: cùng roots đã
cấu hình, thêm flags UI và dùng state `.local/desktop`. Nó là file riêng để chọn
trong MCP client; `.local/mcp.config.json` vẫn không bật backend UI mặc định.
Tắt bằng cách chạy config64tools hoặc bỏ ba cờ; không xóa journal để né pending.

Doctor có thể kiểm cả hai lớp, chỉ đọc live FL:

```powershell
.\.venv\Scripts\python.exe -m flstudio_mcp --config-file '.local\mcp.config.json' doctor --live `
  --desktop-executable $ad --desktop-sha256 $sha --desktop-state-root '.local\desktop'
```

`doctor` không chứng minh đúng active file, đầy đủ nội dung nhạc hoặc mọi UI đã
chạy được. Trên host I3, doctor đạt sau khi sửa môi trường Python và đúng Piano
state root; log/proof trong `.local/i3-live/doctor-repaired.json`.

## Tools bổ sung

| Tool | Hành vi |
|---|---|
| `fl_desktop_status()` | Binary/hash/version, active intent, roots và giới hạn; không UI action |
| `fl_desktop_observe(expected_main_title)` | Đọc cửa sổ FL cùng process và khả năng file dialog; không thao tác |
| `fl_desktop_stage_file(action, job_id, expected_main_title, operator_note)` | Điền owned filename, đọc lại, giữ intent; chưa submit |
| `fl_desktop_submit_file(operation_id)` | Kiểm tra lại context rồi submit đúng một lần; xác minh riêng |
| `fl_desktop_review(operation_id, operator_note)` | Đọc trạng thái và lưu nhận xét explicit, bỏ local block; không replay/restore |

`action`: `save_project`, `open_project`, `export_wav`. Không nhận arbitrary path,
ref, hotkey hay command từ model. Paths lấy từ ArtifactBridge hiện có. Note là
operator attestation sau quan sát, không phải máy tự xác minh source identity.

## Quy trình Save As và mở lại

1. Đọc state, đối chiếu project thật qua UI; stopped và Record off.
2. Gọi `fl_prepare_project_copy(label=...)`, giữ `job_id` và `save_as_path` mới.
3. Mở **File → Save as** bằng quan sát trực quan. Tránh đoán context của phím tắt:
   Ctrl+Shift+S từ Mixer đã mở hộp thoại lưu preset `.fst` trong probe.
4. Gọi `fl_desktop_observe` với title main chính xác từ inventory. Stage
   `save_project` với job ID và note đã quan sát. Backend kiểm dialog FLP,
   PID/process generation/window, destination chưa tồn tại và native state.
5. Đối chiếu filename vừa điền; gọi submit với operation ID trả về. Backend
   snapshot mới, so file type/value/job hash/context; journal durable trước click.
6. Khi dialog đóng, main title phù hợp và collector kiểm file đạt, phase
   `file_collected`. `file_verified=true`, **content_verified=false**.
7. Mở **File → Open**. Stage `open_project` cho copy đã collect, submit riêng.
   Current project phải saved (`changed_flag=0`), source hash phải giữ nguyên.
   Kết quả `reopened_observed` gồm fresh arrangement; kiểm nhạc/Piano/clip riêng.

Không suy tên `project.flp` thành định danh đường dẫn hoặc xác nhận nội dung.
Mỗi file action cần một operation mới; không submit lại operation đã hoàn tất.

## WAV handoff

Chuẩn bị render bằng `fl_prepare_render`/selection tool hiện có, sau khi copy đã
collect và đúng saved source đang mở. Mở File→Export→Wave bằng UI, rồi stage
`export_wav` với render job ID. Submit chỉ chọn đường dẫn, trả
`phase=handoff_required`, `render_started_by_backend=false` và settings chưa được
machine verified. Operator/agent computer use đối chiếu scope/tail/rate/bit depth/
channels/format phụ, Start và đợi hoàn tất, rồi gọi `fl_collect_render`.

I3 đã làm chuỗi này trên copy riêng: Full song/Cut, WAV24-bit/stereo44100Hz,
27.6178004535s so native expectation27.616s; cả6checks PCM đạt, không full-scale
samples. Backend UI không tự Start. Đây là kiểm thử output workflow, chưa có lời
nghe duyệt WAV I3; không dùng lại lời nghe duyệt H3 cho file mới.

## CLI và scripts

`scripts/Desktop-Assist.py` dùng cùng parser với module; source checkout và bundle
đã cài package đều chạy được. Action args là JSON object đúng chữ ký tool, ví dụ:

```json
{
  "action": "save_project",
  "job_id": "ID_32_HEX_TU_PREPARE",
  "expected_main_title": "my-project.flp - FL Studio 2026",
  "operator_note": "Đã đối chiếu project thử và hộp thoại FLP, stopped/Record off"
}
```

```powershell
.\.venv\Scripts\python.exe scripts\Desktop-Assist.py --config-file '.local\mcp.config.json' desktop stage `
  --desktop-executable $ad --desktop-sha256 $sha --desktop-state-root '.local\desktop' `
  --json-file 'stage-args.json'
```

Các action CLI: `status`, `observe`, `stage`, `submit`, `review`. Với `submit`, JSON
chỉ có `operation_id`; với `review`, thêm `operator_note`. `status` không cần args.
Không bọc thao tác UI thành script retry/batch mù; mỗi submit cần đọc kết quả.

## Gián đoạn và bằng chứng

- Journal `operations/<operation_id>.json`, active marker và binary-specific
  snapshots nằm trong state root riêng. Intent flush/fsync/atomic replace trước
  action. Sau crash ở `stage_pending`/`submit_pending` hoặc lỗi ở `needs_review`,
  process mới bị chặn ghi tiếp; không tự retry/fallback hay đoán thành công.
- `staged` cho phép một submit explicit trong5phút sau guards mới. Hết hạn giữ
  intent để review. Cận128operation/root; không tự xóa lịch sử. Artifact TTL giữ
  theo cơ chế hiện có, không được desktop gia hạn ngầm.
- Semantic dispatch có thể `delivered_unverified`; phải đọc lại filename, cửa
  sổ và owned file bằng quan sát riêng. `ok=true` đơn lẻ không là nghiệm thu.
- Review chỉ ghi nhận việc operator đã xem live state/window/output; giữ
  `outcome_proven=false`, `replayed=false`. Nó không hủy dialog, xác minh content,
  undo hoặc tự clear artifact pending. Sau review phải xử lý UI theo quan sát.
- Snapshot/evidence có thể chứa desktop metadata riêng. Giữ local; release không
  thu `.local`, binary bên thứ ba, config người dùng, FLP/WAV hay logs.
- Runner pin native exe/SHA/version, không shell; timeout12s, stdout4MiB/stderr64KiB.
  Không tăng quyền Windows hoặc tắt kiểm ACL của agent-desktop. CLI tự tạo
  `adapter-state` theo policy private-file của nó; không precreate bằng inherited ACL.
- Đây không là transaction chống process cùng quyền cố tình đổi path/UI giữa
  hai phép đọc. I3 từ chối ambiguous/partial/stale snapshots, không hứa every-VST,
  mọi locale, driver khác, unattended restart hoặc machine project identity.

MCP crash thật: child process exit42 ngay sau semantic filename set, trước submit;
process mới thấy `stage_pending`, resubmit bị chặn và output vẫn chưa tồn tại.
Operator quan sát, review read-only rồi Cancel. Submit-crash/unknown-after-click,
hash/window/job conflicts và intent disk failure còn có unit tests; không gộp
unit thành live fault evidence. Full regression I3:543passed/1skip,27tests desktop.

## Runtime và cấu hình đã sửa trên host

Python3.10 base của `.venv` cũ đã không còn. Đã giữ venv cũ trong
`.local/i3-live/venv-py310-unavailable`, tạo lại cùng đường dẫn `.venv` bằng
Python3.12.16 và cài đúng requirements.lock. Cấu hình client vẫn dùng executable
`.venv/Scripts/python.exe`; không chuyển sang Python3.14 ngoài phạm vi hỗ trợ.

Piano manifest đã pin state ở AppData của Codex package; config cũ dùng AppData
logical khác. Sau đối chiếu source SHA/ownership và pending=null, sửa **một env
field `FL_MCP_PIANO_STATE`** về đúng manifest root qua config merge có backup.
Giữ32snapshots/10receipts và handshake; không reinstall/overwrite Piano script.
Đây là sửa config local có chủ đích, được tách khỏi các file cũ phải giữ nguyên.

Hồ sơ raw `.local/i3-live`, tổng hợp `.local/phase-i3-evidence.json`. Giữ các lần
refused ban đầu: preset FST, File menu không có UIA, ACL inherited do precreate
adapter home, và Open dùng1148/1136 khác Save As. Không đánh dấu chúng là passed;
code chỉ được mở rộng sau khi đọc snapshot thật và regression lại.

Nghiệm thu trên một host. Python3.12 đã có full unit/stdio/live UI evidence trong
I3; chưa chạy lại mọi workflow Piano/VST của H3 dưới interpreter mới. I2 trên
Windows sạch/máy thứ hai tiếp tục chờ điều kiện người dùng.

Nguồn: [agent-desktop](https://github.com/vercel-labs/agent-desktop),
tài liệu Windows trong repo agent-desktop tại thời điểm kiểm thử.
I3 gọi public CLI riêng; không sửa hoặc copy implementation của repo này.
