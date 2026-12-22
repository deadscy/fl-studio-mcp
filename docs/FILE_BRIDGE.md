# I1 — Cầu nối file thử nghiệm / 1.0.1

Ngày26/10/2026. **Giữ MIDI làm mặc định; file IPC chỉ opt-in để nghiên cứu.**
Trên host hiện tại, prototype chạy được và không mở/gửi MIDI từ process MCP,
nhưng chưa loại bỏ cấu hình kích hoạt controller. Nó đọc chậm hơn MIDI.
Không có chuyển backend tự động hoặc fallback gửi lại lệnh ghi.

## Đã xác minh trên máy này

Windows x64, Python ngoài FL3.10.11; FL Studio26.1.7.5654/API45, Python nhúng
3.12.1. Copy thử `I1-test.flp`: 4channel, 9pattern, PPQ192, 16bars, tempo ramp
120→160; E Kick index0 là đích pan. Đường dẫn IPC có khoảng trắng/tiếng Việt.
Operator đối chiếu UI/path; API không chứng minh định danh project đang mở.

| Probe | Quan sát | Giới hạn kết luận |
|---|---|---|
| Binary I/O bằng str path | `SystemError` | Chỉ fixture/cách gọi đã thử |
| Binary I/O bằng bytes path | Đọc/ghi roundtrip và fsync đạt | Dùng cho mailbox cố định |
| `os.replace`, `os.remove` trong FL | `SystemError` | Host không dùng rename/delete |
| Tắt input Requests | Heartbeat stale, client từ chối | Chưa bỏ được enabled input |
| Responses output `---`, Requests output102/input102 | 10 lần đọc đạt | Một output assignment còn tồn tại |
| Cả hai outputs `---` | OnInit có heartbeat, ticks0; stale | Reload script vẫn không có OnIdle |
| Requests output101/Responses`---`/input102 | ticks0 | Không đủ để kích hoạt trên lượt thử này |
| Requests output101/Responses102/input102 | Đọc lại đạt | Có tương quan với assignment khớp; chưa biết root cause |
| Save-changes confirmation đang mở | 20 lần đọc đạt | Không suy sang mọi modal/plugin/render |

Không kết luận cần chính xác hai cáp MIDI: thử nghiệm một output assignment vẫn
đọc được. Cũng chưa chứng minh bỏ loopMIDI/driver, dùng port vật lý, hoặc cấu hình
một cáp giữ qua restart. Tên Windows ngoài FL trên host này có hậu tố `2`.
Không có vòng polling/thread/socket nằm ngoài callback FL.

## Độ trễ đọc state

Đo tuần tự `request(state)` bằng `perf_counter`, gồm polling/parse/IPC;
không phải độ trễ audio hoặc benchmark toàn bộ tools. Không retry sample lỗi.
Mỗi hàng là một lượt riêng trên cùng host/copy, không phải thử nghiệm ngẫu nhiên.

| Backend / trạng thái | n | p50 ms | p95 ms | Lỗi sample |
|---|---:|---:|---:|---:|
| File idle, trước restart | 40 | 61.092 | 68.335 | 0 |
| File playback | 40 | 72.849 | 91.734 | 0 |
| File save-changes modal | 20 | 61.642 | 68.112 | 0 |
| File idle, sau restart/mở lại copy | 40 | 109.490 | 137.380 | 0 |
| MIDI idle, sau restart | 40 | 10.779 | 11.607 | 0 |
| MIDI playback | 40 | 10.934 | 11.888 | 0 |
| File bản cuối chỉ đọc, Settings mở | 10 | 61.044 | 71.675 | 0 |

Hai lượt idle sau restart dùng cùng SHA của copy đã lưu. Các lượt file đầu
được thực hiện trước khi lưu lại copy; SHA khác được giữ trong từng report.
MIDI modal chưa đo. Không gộp các lượt activation thất bại/mất reply có chủ đích
vào tỷ lệ0lỗi ở bảng. Không tuyên bố file luôn chậm theo tỷ lệ cố định; cadence
OnIdle trên host thay đổi giữa các lượt, cần đo lại trên máy khác.

## Giao thức và phạm vi

FL controller riêng `FLMCPFileI1/device_FLMCPFileI1.py`, tên hiển thị
`FL MCP File I1 (experimental)`. Source sinh từ cùng Controller công khai đã có;
controller MIDI `FLMCPPhaseA` không bị sửa. Không sao chép implementation Goldwep.

- Một mailbox cố định: `request.json`, `response.json`, `heartbeat.json`, tối đa
  32KiB/message, JSON strict, chặn duplicate key, số không hữu hạn và file ghi dở.
  File host dùng bytes path; client publish một lần, flush/fsync, không rename
  request đang được FL đọc. Stale request được giữ nhưng không replay sau deadline.
- Protocol1, UUID request/session, deadline, single-owner lease, khóa tuần tự.
  Session mới khi OnInit/project load; token/receipt cũ bị xóa. Session không là
  project identity. Heartbeat quá2giây hoặc sai schema bị chặn; partial heartbeat
  đọc tối đa3lần, không phải gửi lại request.
- Ledger256ID chưa hết hạn, không evict để chừa chỗ cho lệnh mới. Duplicate cùng
  ID/nội dung chỉ trả cached response; ID collision bị từ chối. FL xử lý bounded
  trong OnIdle; khả năng exactly-once xuyên host crash không được hứa.
- Mặc định chỉ đọc. Ghi thử **chỉ `set_channel_pan` và `revert_edit`**, cần cờ
  bật trên cả installer/controller và client. Stopped/Record off, expected
  name/value, deferred read-back/receipt và restore guard được dùng lại.
- `pending-write.json` durable ở client và `inflight.json` trước setter trong FL.
  Lỗi sau publish/timeout/crash giữ unknown; ghi tiếp bị `needs_review` qua cả
  client restart/reconnect. Reconnect chỉ capabilities/state, không clear marker.
  Marker host là dấu vết lần ghi cuối, không tự replay hoặc tự phục hồi DAW.
- Chặn symlink/redirected path và network IPC trong setup; không phải sandbox
  chống một process cùng quyền cố tình thay directory sau preflight. Chỉ dùng
  thư mục local do operator quản lý, không share mailbox giữa hai FL instances.

Experimental MCP expose cùng64tool schemas để dùng lại client nhưng **không đạt
đủ64workflow**: transport/tempo/setters khác bị chặn; Piano/artifact/song services
không được cấu hình ở CLI này. Phải đọc `fl_capabilities` của backend đang chọn.
File IPC không tạo thêm API Playlist clips, preset hoặc render tự động.

## Kết quả phục hồi

- Pan E Kick0→0.125→0: native read độc lập sau setter và receipt restore đạt.
- Mất reply có chủ đích: setter đã chạy, client timeout; pending giữ qua client
  restart và chặn ghi mới. Không tự retry/restore. Quan sát UI + native, lưu xác
  nhận local bằng `review-write`, sau đó gọi restore receipt riêng và đọc lại0.
- Client child exit42 ngay sau publish, trước poll đầu tiên: OS nhả owner lock,
  marker vẫn giữ, pan đã thành0.125; client khác chỉ đọc được, ghi bị chặn.
  Review explicit và restore riêng đạt. Đây là process crash, không phải mất điện.
- File→Exit khiến FL thoát hẳn; cùng experimental MCP PID420 vẫn sống, đọc cũ bị
  chặn, reconnect chỉ đọc nhận session mới. Watcher reconnect vào project mặc định
  lúc khởi động; sau đó mở lại I1copy và chạy40sample riêng đạt. Mapping101/102
  giữ ở lượt này. Một lượt Alt+F4 trước đó trở về102/102, chưa biết root cause.
- Project reload đổi session/invalidate tokens và receipts; duplicate/collision,
  stale/partial/oversize, owner lease và disk-intent failure có regression tests.
  Không gộp unit tests thành bằng chứng mọi fault đã xảy ra trên FL thật.
- Bản controller cuối được cài lại **tắt ghi**, read-only10sample đạt. FL đã về
  `FL MCP Phase A`, Requests input102/Enabled, Requests output101/Responses102;
  Responses input và Codex input tắt. Config client mặc định giữ nguyên.

`OnDeInit` cố ghi active=false; heartbeat sau bỏ chọn ở lượt cuối vẫn chứa
active=true cũ. Vì vậy không dựa vào shutdown flag để chứng minh FL đã dừng;
timeout freshness và native reconnect là các kiểm tra thực tế. Không hứa shutdown
unattended hoặc một restart thành công loại bỏ toàn bộ rủi ro mapping H1/H2.

## Cài và chạy thử riêng

Lệnh từ thư mục source hoặc offline bundle đã cài package1.0.1; thay Hardware
root bằng **User data folder thực tế**. Ngắt MCP MIDI trước khi đổi controller;
chỉ làm trên bản sao project. Không cần bật ghi để thử heartbeat/read.

```powershell
$ipc = Join-Path $PWD '.local\file-i1'
$hardware = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Image-Line\FL Studio\Settings\Hardware'
.\.venv\Scripts\python.exe scripts\File-Bridge.py --ipc-root $ipc install --hardware-root $hardware
```

Trong F10/MIDI chọn `FL MCP File I1 (experimental)` trên input riêng đang Enable.
Trên host hiện tại đã đạt với input102/output Responses102 và Requests output101.
Chưa bỏ assignment chỉ vì process MCP không gửi MIDI. Đóng Settings rồi kiểm tra:

```powershell
.\.venv\Scripts\python.exe scripts\File-Bridge.py --ipc-root $ipc status
.\.venv\Scripts\python.exe scripts\File-Bridge.py --ipc-root $ipc reconnect
.\.venv\Scripts\python.exe scripts\File-Bridge.py --ipc-root $ipc io-probe
.\.venv\Scripts\python.exe scripts\File-Bridge.py --ipc-root $ipc probe state
.\.venv\Scripts\python.exe scripts\File-Bridge.py --ipc-root $ipc config --output '.local\file-i1-client.json'
```

`config` tạo file JSON **mới** với entry `flstudio-file-i1`, không merge/overwrite
config client. Chỉ thêm entry đó vào client khi muốn thử; không chạy hai backend
ghi cùng project. Logs xoay vòng1MB×4 theo PID trong `ipc/logs`, stderr giữ riêng
stdout MCP. Trạng thái local/status không phải xác nhận project/live API.

Để thử pan trên copy đã đối chiếu, cài lại bằng `--allow-test-writes` **trước**
`install`, Reload controller, rồi dùng benchmark sau. Không bật trên project làm
việc. Không dùng khi prior pending chưa được review.

```powershell
.\.venv\Scripts\python.exe scripts\Probe-File-Bridge.py --backend file --ipc-root $ipc `
  --project-copy (Join-Path $PWD '.local\i1-live\manual-project\I1-test.flp') `
  --samples 40 --write-test --channel 0 --expected-name 'E Kick' `
  --output '.local\file-pan-new.json'
```

Benchmark chặn context sai, ghi checkpoint và dừng ngay khi lỗi. Restore trong
roundtrip chỉ chạy sau setter thành công + read-back đúng; khi unknown thì dừng.
`--backend midi --request-port 'FL MCP Requests 2' --response-port 'FL MCP Responses 2'`
dùng được cho đối chứng sau khi trả controller về Phase A, bỏ `--write-test`.
Playback/modal do operator mở và ghi rõ loại modal; script không tự thao tác UI.

Khi unknown: đọc state/inventory, đối chiếu UI/project, xem pending/raw receipt;
**không xóa marker rồi gửi lại setter**. Nếu đã xác minh đủ để nhận trách nhiệm
tiếp tục, dùng `review-write --request-id <32hex> --channel ... --expected-name ...
--expected-pan ... --note 'quan sát thực tế'`. Nó chỉ đọc và archive sự không chắc
chắn, không xác nhận setter cũ đã/không chạy hay đúng project, không tự restore.
Receipt có thể mất khi FL/project reload; không suy đã review là có thể revert.

Trở về MIDI: disconnect client file, chọn lại Phase A và giữ mapping101/102,
reconnect MIDI bằng reads. Có thể để controller thử nằm cạnh, gate ghi tắt.
Gỡ riêng sau khi bỏ chọn/đóng FL và xử lý pending:

```powershell
.\.venv\Scripts\python.exe scripts\File-Bridge.py --ipc-root $ipc uninstall --hardware-root $hardware
```

Gỡ kiểm ownership/hash/lease/pending/fresh heartbeat, backup trước xóa đúng script
và manifest; giữ IPC, logs, backups, file người dùng và toàn bộ MIDI controller.
Không xóa folder đệ quy, cáp loopMIDI hoặc mapping FL.

## Nguồn và phạm vi còn lại

Tham khảo Goldwep tại commit
[`68cd3996fe1c0d9fa3e4ffc5ca105315d147e07f`](https://github.com/Goldwep/FLStudio-MCP-Goldwep/tree/68cd3996fe1c0d9fa3e4ffc5ca105315d147e07f),
MIT ©2026Goldwep; đọc README, file_ipc.ts, bridge controller và probe report.
Nguồn public/giới hạn: [RESEARCH.md](RESEARCH.md). API callbacks dùng
[Image-Line MIDI scripting](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/midi_scripting.htm).
Không dùng REA/private API, sửa binary FL/FLP hoặc suy quyền phân tích thương mại.

Raw evidence local trong `.local/i1-live/`, tổng hợp/checksums trong
`.local/phase-i1-evidence.json`; không thu project/log riêng vào release ZIP.
Giữ cả lượt thất bại ban đầu: `pytest-first.log` ghi race WinError32 khi replace
request đang được FL/worker đọc; đã chuyển sang fixed mailbox publish-once và
regression lại. Báo cáo so sánh không được dùng để tuyên bố Goldwep chậm/không ổn:
đây là prototype độc lập trên FL2026, không phải benchmark code Goldwep.

I1 local research kết thúc với quyết định **go cho experiment, no-go đổi mặc định**.
Còn cần Windows VM sạch/máy thứ hai, Python3.11/3.12 live, driver/physical device
và nhiều restart/activation fixtures. CI matrix đã cấu hình nhưng chưa chạy
remote trong workspace không có Git remote. Không đổi license/publish repo thay
chủ dự án. Chưa có bằng chứng để bỏ MIDI/loopMIDI hoặc nghiệm thu backend file
thay thế toàn bộ workflow1.0.
