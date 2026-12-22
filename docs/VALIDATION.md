# Biên bản xác minh — FL Studio 2026 / Windows

> Đường dẫn máy thử trong tài liệu đã được thay bằng ví dụ. Các mốc dưới đây ghi lại kết quả tại thời điểm thử từng phiên bản. Xem [nghiệm thu I6](PRESET_LOAD.md#nghiệm-thu) cho bản 1.4.0.

## Kết quả của các bản trước

**A–F, G1 và pilot G2/G3/G4/H1/H2 đã kiểm thử trong phạm vi và giới hạn ghi dưới đây.**
Server **1.0.0**, controller **0.8.0**, protocol1; **64 tools, 485 tests đạt, 1 bỏ qua**.
H2 bổ sung cài đặt/vận hành Windows; xem biên bản H2 ở cuối. Các mốc trước giữ
số tools/tests và giới hạn tại thời điểm nghiệm thu tương ứng.
G1 đã lưu/mở lại copy16bars/120BPM, WAV32s đạt PCM; người dùng nghe đạt, journal completed.
Piano Roll vẫn cần UI chạy script; đặt Playlist clips/Save As/export cũng cần UI.
Không dùng mô phỏng thay runtime. Các mục lịch sử giữ version/số test tại thời
điểm nghiệm thu; trạng thái RC và phần cần duyệt ở mục H3 cuối tài liệu.

## Môi trường

- Dự án: `C:\Projects\fl-studio-mcp`; venv Python 3.10.11, Windows x64 build 26300.
- FL Studio 2026: **26.1.7.5654**, MIDI scripting **API 45**.
- A kiểm thử trên `MCPtest.flp`; B mở rộng trên bản Save As riêng
  `.local\fixtures\phase-b-validation.flp`, Pattern mode, 140 BPM, stopped, Record tắt.
  File gốc ở `<test-folder>\MCPtest\MCPtest.flp` không bị lưu đè.
- C1 dùng bản Save As riêng `.local\fixtures\phase-c-validation.flp`, giữ fixture B.
- Controller đã cài tại User data folder:
  `%USERPROFILE%\Documents\Image-Line\FL Studio\Settings\Hardware\FLMCPPhaseA\device_FLMCPPhaseA.py`.
- Cấu hình client: `.local\mcp.config.json`, executable
  `C:\Projects\fl-studio-mcp\.venv\Scripts\python.exe`.
- Tên RtMidi đã xác nhận: request **output** `FL MCP Requests 2`, response **input**
  `FL MCP Responses 2`. Cáp/controller `CodexAgent` có sẵn được giữ nguyên.

## Các kiểm tra đã qua

| Kiểm tra | Kết quả |
|---|---|
| Installer, cập nhật có backup, source/installed hash | Qua |
| `scripts/Test.ps1` | **166 passed**, ruff sạch |
| `python -m pip check` | Không có dependency lỗi |
| MCP stdio subprocess: initialize/list/call, cwd khác repo | Qua, **14 tools**, đủ sáu setter và restore |
| SysEx loopback trước khi gán FL | Qua, 128 bytes; chỉ chứng minh MIDI driver |
| `doctor --live` | `live_verified=true`, API 45 |
| `Smoke-Live.py --inspect --writes` | Read, inventory và writes đều verified |
| Tempo có phần lẻ | **140 → 140.125 → 140 BPM**, giá trị đọc lại khớp |
| Play/stop | Đã xác nhận phát; cuối test playing=false, recording=false |
| Channel toàn cục | 3 channel, tên Unicode/volume/pan/mute/routing khớp manifest; không phụ thuộc bộ lọc group |
| Mixer | Nút **+** thêm insert 17; inventory tăng từ 17 lên **18 mục** gồm Master, không reload controller khi thêm |
| Pattern trống | A đã thử bank 0/current slot 1 `Pattern 1` |
| Pattern có dữ liệu | B đọc đúng slot **1/3/7**, current 7; cursor offset 0/1/2 với limit=1 |
| Fixture độc lập | `fixture_verified=true` với limit=1 và limit=16 |
| C1 đọc/ghi | Đủ sáu setter trên channel 2 và insert 17; đọc lại độc lập, restore khớp manifest |
| C1 guards thật | No-op, expected name/value cũ, index ngoài range và đang phát đều đúng |
| C1 deferred | Mute mixer xác nhận qua OnIdle sau khi getter tức thì chưa đổi |

Đường kiểm thử: SDK MCP client → server subprocess → RtMidi/loopMIDI → FL controller
→ API thật → phản hồi ngược lại. Đã quan sát Script output nạp controller 0.3.0/API 45
và đối chiếu tempo/mode/transport/mixer với UI.

Artifact:

- `.local/live-smoke-final.json`: kết quả A/ghi và B ban đầu trên project trống, bridge 0.2.0.
- `.local/live-doctor.json`: runtime/capability/state của lượt A.
- `.local/phase-b-baseline.json`: baseline trước khi tạo fixture, mixer 16 insert.
- `.local/phase-b-before-fix.json`: bằng chứng lỗi sparse pattern ở bridge 0.2.0.
- `.local/phase-b-filtered.json`: bridge 0.2.1, limit=1, UI đang lọc `B Lead` (1 channel).
- `.local/phase-b-final.json`: bridge 0.2.1, limit=16, UI lọc `Unsorted` (2 channel).
- `.local/phase-b-evidence.json`: tổng hợp baseline/kết quả, hash controller và fixture.
- `docs/fixtures/phase-b-expected.json`: manifest mong đợi, không sinh từ kết quả MCP.
- `.local/phase-c-smoke.json`: fixture trước/sau, sáu lần sửa/khôi phục và state cuối.
- `.local/phase-c-smoke.stderr.log`: log request có các rejection được mong đợi.
- `.local/phase-c-doctor.json`: runtime hiện tại, gồm deferred_readback=true.
- `.local/phase-c-evidence.json`: tổng hợp kết quả và hash source/controller/fixture.
- `.local/phase-c-immediate-read-failure.json` và `.stderr.log`: lỗi xác minh tức thì
  trước khi hỗ trợ OnIdle; không dùng làm kết quả nghiệm thu.
- `%LOCALAPPDATA%\FLStudioMCPPhaseA\logs\server.log`: log có xoay vòng.

Các file smoke tên khác trong `.local` thuộc các lượt chẩn đoán trước đó. Dùng
hai report `phase-b-filtered`/`phase-b-final` cho kết quả B sau sửa sparse pattern.

## Fixture B

Save As trước khi chỉnh dữ liệu. Hai lần Clone tạo tổng 3 Sampler; group `B Lead`
chứa channel index 2, `Unsorted` chứa 0/1. MCP vẫn trả đủ 0/1/2 ở cả hai bộ lọc.
Tên tiếng Việt và các thuộc tính khớp manifest với sai số số thực tối đa 1e-6.

Nút **+** của mixer tạo insert 17; tổng mới là 18 tính cả Master. Insert mới có
volume 0.625, pan -0.5, muted=true và được channel 2 route tới.

Ba pattern có dữ liệu step ở offset 0/4/8 trên channel 0/1/2 tương ứng. Đọc lại
`getGridBit` trong Script output trả 1 cả ba lần. Fixture dùng Sampler chưa nạp sample,
nên không dùng việc phát tiếng để nghiệm thu. MCP B chỉ đọc tên/current pattern,
không có tool đọc/ghi nốt.

Sau test đã lưu fixture riêng và để mở trong FL, bộ lọc All, current pattern 7.
Hướng dẫn tái tạo/chạy lại: [fixtures/README.md](fixtures/README.md).

## C1 — kết quả runtime

Trên bản sao riêng, kiểm thử qua SDK MCP client/server subprocess thật:

| Target | Thuộc tính | Ban đầu → yêu cầu → khôi phục |
|---|---|---|
| Channel global 2 | Volume | 0.75 → 0.4375 → 0.75 |
| Channel global 2 | Pan | 0.375 → -0.375 → 0.375 |
| Channel global 2 | Mute | false → true → false |
| Insert 17 | Volume | 0.625 → 0.4375 → 0.625 |
| Insert 17 | Pan | -0.5 → -0.375 → -0.5 |
| Insert 17 | Mute | true → false → true |

Mỗi thuộc tính: setter trả verified, inventory đọc độc lập khớp, no-op không có
receipt, expected cũ/tên cũ và index 1000000 bị từ chối, restore qua edit_id đã qua.
Guard playing được thử thật bằng play → setter no-op bị từ chối → stop. Record-on,
busy, load, delayed/ignored setter, timeout và receipt conflict có tests mô phỏng.

Đã thử native saveUndo/undo trên bản sao C: volume 0.5 → 0.375, sau undo vẫn 0.375.
Hằng midi.UF_KNOB không có trên host; probe tiếp theo dùng giá trị manual 32.
Đã khôi phục bằng setter và đối chiếu inventory. Không bật native_undo.

Lượt đầu đọc mixer mute quá sớm trả verification_failed; request đọc sau đã thấy
muted=true. Bản cuối trì hoãn phản hồi qua OnIdle, không retry setter; lỗi đã có
regression tests. Capability/Script output xác nhận controller thật bật chế độ này.
Mô tả hợp đồng và giới hạn: [EDITING.md](EDITING.md).

## Khác biệt API tìm được khi chạy thật

1. Tempo: tại UI 140 BPM, getter mặc định/flag 0 trả 140000; flag 1 trả 140.0.
   Đã kiểm chứng setter flag 1 rồi thử 140.125 qua MCP. Code dùng flag 1 rõ ràng
   và từ chối BPM host bất thường. Test doubles đã sửa theo quan sát này.
2. Mixer: trackCount() trả 18 có utility track, nhưng index 17 gây cảnh báo FL.
   getTrackCount() trả số insert thực (16); code đọc Master cộng insert, không đưa
   utility vào danh sách. Số lượng là động, có regression test tăng 16 lên 20 insert.
3. Trang mixer 16 dòng gây timeout trên đường truyền hiện tại. Budget trang 1024
   bytes đã qua; không kết luận đây là giới hạn mọi MIDI driver. Không tự cắt tên.
4. `patternCount()=3` với slot 1/3/7, còn `patternMax()=999` trên host này. Bản 0.2.0
   đã nhầm count thành cận index và trả 1/2/3. Bản 0.2.1 quét tới maximum và dùng
   `isPatternDefault()` bỏ slot trống mặc định (API >=23). Smoke cũ chỉ kiểm tra đủ
   số lượng nên bỏ lọt lỗi; smoke mới có manifest index/thuộc tính và kiểm tra cursor.

## Giới hạn và kiểm thử tiếp theo

- Đã thử 3 channel, B Lead/Unsorted, pattern có step, Unicode và mixer mở rộng.
  Chưa stress test project lớn/nhiều plugin hoặc đang thay đổi đồng thời khi phân trang.
- Busy/dialog/load, đóng FL/disconnect và Record guard có unit tests; chưa thử đủ
  các tình huống đó trực tiếp trên FL.
- Chưa xác minh host/API khác. CI Windows đã cấu hình nhưng chưa chạy từ xa.
- Tại lượt C1 ban đầu mới thử channel 2/insert 17. C3 đã bổ sung Master ghi thật
  và Piano Roll, xem mục cuối. Automation, native undo mọi thuộc tính, Record bật
  trực tiếp, plugin/routing vẫn chưa nghiệm thu.
- A thay đổi tempo rồi khôi phục và không lưu project gốc. B lưu fixture riêng.
  State đọc cuối: stop, Record tắt, 140 BPM, vị trí chuẩn hóa 0.

## Chạy lại từ ổ M

```powershell
Set-Location -LiteralPath 'C:\Projects\fl-studio-mcp'
$env:FL_MCP_REQUEST_PORT = 'FL MCP Requests 2'
$env:FL_MCP_RESPONSE_PORT = 'FL MCP Responses 2'
.\.venv\Scripts\python.exe -m flstudio_mcp doctor --live
.\.venv\Scripts\python.exe scripts\Smoke-Live.py --inspect
.\.venv\Scripts\python.exe scripts\Smoke-Live.py --limit 1 --expect docs\fixtures\phase-b-expected.json
.\.venv\Scripts\python.exe scripts\Smoke-Live.py --control-writes --channel-index 2 --mixer-index 17 --expect docs\fixtures\phase-b-expected.json
```

Chỉ dùng `--writes` trên project thử đang dừng/Record tắt khi cần kiểm thử ghi.
Lệnh `--expect` cần mở đúng fixture và chọn current pattern 7; C1 dùng bản sao C.
# C2 pilot — 2026-10-23 (server 0.4.0, MIDI controller 0.3.0)

Windows/Python 3.10.11, FL Studio 26.1.7.5654/API 45. **204 tests passed**, Ruff
clean, pip check clean; all PowerShell scripts parsed. Package updated in the
venv at `C:\Projects\fl-studio-mcp`. C2 adds 38 tests for schema/ranges, duplicate JSON keys,
non-finite numbers, replay/conflict, dialog cancellation, expiration before/after
confirmation, partial failure, exact restore, original note properties/duplicates,
filter quantization, process lock/restart, persistent bounds and script preservation.
MCP subprocess test lists 20 tools and keeps simulation explicitly separate.

## Runtime observations

- MIDI import `flpianoroll`: ModuleNotFoundError. Piano Roll imports of channels,
  patterns, transport/general: unavailable. This prevents assuming a shared API.
- Read-only Piano Roll score probe: PPQ 96, signature 4/4. An attempted file-write
  probe failed with `_io.FileIO` SystemError. Final generated runtime has no file,
  network, eval/exec or MIDI-module operations.
- Installed dedicated `FL MCP C2.pyscript`; existing CodexAgent and factory scripts
  left unchanged. Probe script archived under `.local`, removed from FL menu.
- ScriptDialog checkbox starts unchecked and reset-on-run; execute/addNote/getNote/
  deleteNote/ShowMessage were exercised on the running host.

## Separate C2 fixture

Saved **`.local/fixtures/phase-c2-validation.flp`** from the open C1 copy before
writing notes. Visually checked project title, pattern 7 `B Kết`, Piano Roll
channel 0 `B Kick - Nhịp`, stopped, Record off, 140 BPM.

| Stage | Verified result |
|---|---|
| Initial independent read | PPQ 96, 4/4, 0 notes |
| Append 1 | pitch 60, time 0, length 96, velocity .5, pan .25, color 3, muted false |
| Independent read | Same note; fcut/fres committed to 128/255 ≈ .501961 |
| Append 2 after fix | pitch 67, time 192, length 48, velocity .75, pan .75, color 5, muted true; first note retained |
| Restore append 2 | 1 note; first note's 16 properties match |
| Restore append 1 | 0 notes |
| Final independent read | 0 notes, PPQ 96, 4/4; baseline restored |

The initial next append was correctly refused due to filter quantization after
script return: immediate .5 became .501961. No second note was written on that
failure. Fixed snapshots/default new-note filters to use the observed committed
8-bit representation, then completed the sequence above. Regression tests include
midpoint stability and rejecting an actual one-step filter change.

Prepared scripts were run through the FL menu/verified Run last shortcut. Exact
JSON observed in result dialogs was transcribed and validated through the shared
PianoBridge CLI. Evidence is **assisted UI**, not an automatic MIDI/file result.
Independent subsequent scripts confirmed committed state, including after restores.

A further live check exercised default velocity .8 and non-binary pan .37 on
pitch 64, time 96, length 72. Immediate API values were .8/.37, then independent
read showed .796875 (102/128) and .367188 (47/128). Normalization now uses the
committed 1/128 grid for velocity/pan, reports prepared normalized note rows, and
has a regression test. The receipt restored this note; another independent read
confirmed 0 notes. Other note defaults (color 0, muted false) were also observed.

Real MCP stdio → MIDI read_state and C2 status/prepare/cancel also passed, with
20 tools, `executed=false` for preparation, bad correlation/result and boolean-pitch
schema rejected, final pending=null, idle script restored. This test prepared and
cancelled a read without triggering FL; it does not substitute for the UI tests.
Transport remained stopped, Record off, 140 BPM. C1 channel/mixer/pattern manifest
was checked read-only after C2.

## Saved evidence and limits

Saved final C2 fixture SHA-256:
`1417429A0BABC7057124086A3886F670C007E388A0F08264916842ADCE150383`.
B fixture stayed `C05AC4909D03F7CE711E23BF565915D35693B440EFC804B7BFA6A81C878D6360`;
C1 stayed `A1EE2348B620EAF16E9C9E08C26DBED1C556A9A8D9AB927E1DB5D18EF06BB704`.
The user's original project was not overwritten.

Local evidence: `.local/c2-observed-*.json`, `c2-accepted-*.json`,
`c2-mcp-live.json`, `c2-evidence.json` and the saved C2 project. Result JSON contains
actual fixture notes, deliberately stored outside tracked source files.

Live scope was 0–2 notes on one project/channel/PPQ; limit 8, more complex existing
note properties, duplicate notes, cancellation/expiry/partial failures and altered
transport preflight are unit-tested, not all exercised live. No native undo,
large project, other FL host, automation or audio output verification is claimed.
Automatic trigger/result channel, runtime transport and target identity remain
unverified/unavailable in this implementation. These limitations are explicit in
tools, instructions and [PIANO_ROLL.md](PIANO_ROLL.md); C2 is accepted as a bounded
**assisted UI pilot**, not as full autonomous Piano Roll control.

# C3 — 23/10/2026 (server 0.5.0, MIDI controller 0.3.0)

Giai đoạn C hoàn thành trong phạm vi C1/C2/C3 đã mô tả trên host hiện tại.
**230 tests passed**, Ruff sạch; pip check không có dependency lỗi. PowerShell
scripts parse thành công, installer chạy hoàn tất với `-PianoResults file`, giữ
nguyên hai cổng có suffix 2. MCP stdio thật initialize/list/call trả **23 tools**.
Read/collect sau khi cài lại xác nhận file_channel_verified=true, pending=null.
Đã đăng ký Codex entry flstudio-phase-a trong config.toml bằng command/env ổ M,
file mode; parse TOML và đối chiếu bảo toàn toàn bộ setting cũ. Backup cùng thư mục
tên config.toml.bak-flstudio-c3-20261023. SDK MCP client dùng đúng entry đã đăng ký,
cwd ngoài repo, initialize/list 23 tools/read_state/piano_status đều đạt. Tiến trình
Codex hiện tại cần nạp lại kết nối/cấu hình để dùng server mới trong hội thoại.

## Kết quả runtime mới

Probe C3 đọc challenge và ghi proof/PPQ thành công vào tệp JSON tạo sẵn trong
Settings/Piano roll scripts. Probe C2 ghi ra ngoài thư mục này bị SystemError;
không đủ cơ sở kết luận mọi file I/O không khả dụng. C3 dùng đường dẫn riêng cố
định trong thư mục script, không đổi security setting, không private API. Probe
được lưu vào .local rồi gỡ khỏi FL; script CodexAgent/factory được giữ nguyên.

Save As riêng `.local/fixtures/phase-c3-validation.flp`; visually verified project,
pattern 7 B Kết, Piano Roll channel 0 B Kick - Nhịp, stopped/Record off, 140 BPM.
Các thao tác dưới đây dùng SDK MCP client → server stdio thật; script được chạy
qua UI FL, JSON do FL ghi trực tiếp được collect, không chép JSON từ hộp thoại.

| Kiểm thử trên FL thật | Kết quả |
|---|---|
| Initial read | 0 nốt, PPQ96, signature 4/4 |
| Accept khi chưa tick checkbox | Cancelled, outcome_unknown=false; không ghi |
| Append | 64 nốt, gồm một cặp trùng; velocity/pan theo lượng tử hoá đã xác minh |
| Chạy lại cùng append trước collect | Bỏ qua job đã claim; file kết quả không đổi, lượt read vẫn 64 |
| Append với snapshot ban đầu cũ | Conflict trước dialog/ghi; outcome_unknown=false |
| Edit | Hai nốt thay pitch/time làm đổi thứ tự; một nốt đổi cả length/velocity/pan/color/muted; vẫn 64 |
| Delete | Xoá ordinal snapshot 0/5/20; còn 61 nốt đúng dữ liệu mong đợi |
| Restore delete | 64 nốt, toàn bộ score khớp sau edit |
| Restore edit | 64 nốt, toàn bộ score khớp sau append |
| Restore append | 0 nốt, PPQ/signature khớp baseline |
| Final read độc lập | Khớp baseline 0 nốt |
| Installer + wrapper read/run/collect | Qua; handshake file mode được xác nhận lại sau cài |

Mỗi write/restore đều trải qua **awaiting_verification với UUID mới → chạy read
riêng → collect → accepted/post_commit_verified=true**. Receipt append/edit/delete
chỉ tồn tại sau bước verify, được tiêu thụ khi restore. Không tick/snapshot cũ
không phát sinh write. Claim chặn replay trên host; undo về trước/crash/partial
JSON, sai nonce, kết quả commit khác kế hoạch và lỗi ghi claim có unit tests.

Thử thêm C1 trên cùng bản sao: Smoke-Live.py --control-writes với channel-index 0,
mixer-index 0. Đủ sáu thuộc tính channel/Master, independent read, no-op/conflict/
index, restore và guard đang phát; control_writes_verified=true, manifest B cuối
khớp. Kết thúc stopped, Record off, BPM140, song_position_normalized=0.
Project C3 được lưu sau khi khôi phục; các project trước không thay đổi hash.

## Evidence và phạm vi

- `.local/c3-live/*.json`: jobs/results qua MCP stdio, gồm execute/verify tách biệt.
- `.local/c3-append-immediate.json`: phản hồi trực tiếp trước lượt read sau commit.
- `.local/FL MCP C3 Probe.pyscript`, `.local/FL-MCP-C3-probe.json`: probe đã lưu.
- `.local/phase-c3-master-smoke.json`, `.stderr.log`: C1 Master và inventory cuối.
- `.local/phase-c3-install.log`, `.local/c3-after-install-result.json`: cài/nối lại.
- `.local/c3-codex-registration.json`, `.local/c3-codex-smoke.json`: entry đã đăng ký và live smoke từ cwd ngoài repo.
- `.local/phase-c3-evidence.json`: các phép đối chiếu score, trạng thái và SHA-256.
- `.local/c3-audit.py`: kiểm tra lại các JSON và hash đã lưu, không điều khiển FL.

SHA-256 C3 đã lưu: `D7121923245FC066098BBF739012B98876E33CCC94BFC987FDAFB98F2CAF3C2F`.
B/C1/C2 giữ nguyên các hash ghi ở trên. Project gốc MCPtest.flp giữ nguyên
`C0EBDC7038478E370BC796D168EA9DB82A33E85D8442DE97553BC092FB0DAA05`.
Controller source/installed vẫn khớp
`8CEFA9C7F7938D061F97C782114C26AB7D5C82955212816C3C2CD4BD20377A13`.

Giới hạn score file mode 512 có unit tests; **live mới 64 nốt** trên một channel,
PPQ96/4-4. Không xác nhận host/path/PPQ khác, nhiều instance, native undo, automation,
marker, project lớn hoặc tác động âm thanh. Runtime Piano Roll chưa có target ID,
transport guard hay API trigger đã xác minh; prepare không thực thi, UI vẫn kiểm
tra đích và stopped/Record off. File source là fl_file, target_machine_verified
vẫn false. Chi tiết và luồng sử dụng: [PIANO_ROLL.md](PIANO_ROLL.md).

# D — 0.6.0, 2026-10-23

Server và controller 0.6.0 đã cài/nạp lại trên FL Studio 26.1.7.5654/API45,
MCP stdio thật → loopMIDI Requests/Responses 2, protocol1. MCP trả **37 tools**,
cả 14 capability D bật. Full suite **263 passed in 9.17s**, Ruff và pip check sạch;
PowerShell helper mới parse thành công. Không dùng REA/private API/dịch ngược.

## Kết quả live

Lưu bản sao `.local/fixtures/phase-d-validation.flp` từ fixture C3 trước thử.
`scripts/Smoke-Workflow.py --writes` chạy lại sau khi nạp controller cuối:

- Đổi tên Unicode, đổi màu rồi restore trên channel2, insert17, pattern7.
- Solo channel2/insert17 rồi restore toàn bộ mute bank; giữ mute có sẵn.
- Route channel2 từ insert17 sang insert1 rồi restore.
- Connect send insert1 → insert17, đọc lại active/level; reverse17 →1 bị chặn
  vì feedback cycle; restore route mới về inactive.
- Đọc/ghi/đọc độc lập/restore ba cửa sổ steps16 bit của 3 channel trong pattern7.
- Create tên slot8 mặc định rồi restore metadata. Không clear notes.
- `workflow_verified=true`, `cleanup_errors=[]`. Kết thúc stopped, Record off,
  BPM140, vị trí0. Inventory B cuối khớp manifest, pattern7 được chọn, bank1/3/7.

Demo riêng trên project thử: tạo pattern8 **D Groove**, ghi channel0 bốn grid bits
0/4/8/12. `fl_open_piano` chuyển channel1, C3 append bốn nốt bass; channel2 thêm
tám melody. Cả hai được đọc độc lập sau commit mới cấp receipt. Native clone8→9
tạo **D Groove #2**. Mở lần lượt channel0/1/2 trong pattern9 và đọc C3: số nốt
4/4/8; toàn bộ score (PPQ/signature/16 trường mỗi note) khớp source. Đây là xác
minh fixture riêng; `fl_clone_pattern` vẫn báo `content_verified=false`, không
suy ra mọi event pattern được clone đúng hoặc có destructive clone undo.

Demo đã Save As thành `.local/fixtures/phase-d-demo.flp` (50,193 bytes), sau đó
mở lại baseline D. Ba channel là Sampler chưa nạp sample; chỉ kiểm tra dữ liệu,
chưa nghe/xác minh âm thanh. Project baseline D không bị ghi đè bằng demo.

## Lỗi host phát hiện và hồi quy

1. Capability reply ban đầu 1162 bytes không qua đường MIDI; bỏ metadata dư,
   còn dưới budget1024. Có test full encoded envelope.
2. RGB0xFF2000 bị host đọc lại thành0xFF2014; không cấp receipt sai. Đã phục hồi
   channel2 bằng fresh read và màu baseline, xác nhận lại. Palette D yêu cầu mọi
   thành phần>=20; regression test chặn màu thấp trước setter.
3. `getRouteToLevel` route inactive ném RuntimeError. Chỉ gọi getter khi active;
   public inactive level null, undo route mới không cố ghi hidden level.
4. `openEventEditor` có thể toggle Piano Roll đóng và caption trong callback còn
   cũ. Thêm showWindow/setFocused, live chuyển đúng 3 channel và pattern clone;
   test lặp open giữ visible. Vẫn yêu cầu kiểm tra title qua UI trước script.

Tests D còn gồm schema strict, stale token/project epoch, busy/playing/recording,
Unicode reply preflight, conflict restore, solo mutes, cycle, deferred setter một
lần, timeout không receipt, clone scope, standalone installer và MCP SDK calls.

## Evidence và giới hạn

- `.local/phase-d-final-smoke.json`, `.stderr.log`: full D read/write/restore.
- `.local/phase-d-inventory-final.json`: inventory/fixture_verified=true sau restore.
- `.local/d-demo/*.json`: prepare/commit/verify, source và clone cho ba channel.
- `.local/phase-d-pytest.log`, `.local/phase-d-pip-install.log`: checks/cài0.6.0.
- `.local/d-audit.py`: audit JSON, so sánh full score và hash; không điều khiển FL.
- `.local/phase-d-evidence.json`: audit tổng, controller/dataset/protected hashes.

Controller cài là bản nhúng hai module, khớp `installer.controller_source()`;
SHA-256 `c7ac338425ede2a6f8e025d4861dc72593d4e80453a21e9c2ce7a4e32d8b8228`.
Project gốc MCPtest và B/C1/C2/C3 giữ nguyên từng hash đã ghi trước D, audit đạt.

D nghiệm thu trong phạm vi này trên một host. Chưa thử host khác, bank>64 cho
solo/routing (cố ý từ chối), project lớn, sidechain creation, automation/event
clone đầy đủ, plugin/audio/render/native undo. Grid restore chỉ bảo vệ bits;
Piano Roll còn assisted UI và `target_machine_verified=false`. Quy tắc token,
receipt, rollback project copy và CLI: [WORKFLOW.md](WORKFLOW.md).

# Nghiệm thu E — Plugin và tín hiệu (0.7.0, 23/10/2026)

## Phạm vi và cài đặt

Triển khai tại `C:\Projects\fl-studio-mcp`, giữ entry/cổng MIDI đã cấu hình. Đối chiếu public
Image-Line MIDI API; không dùng REA, binary analysis hoặc private API. Host vẫn
**FL Studio26.1.7.5654/API45**. Sáu tools mới, tổng **43 tools**, protocol1.
Runtime plugin được installer nhúng cùng workflow/controller thành một script
độc lập; FL không cần cài package MCP. Venv đã nâng package0.7.0, controller đã
reload qua UI và Script output báo `0.7.0 ready; API45; OnIdle read-back True`.

Core capability reply giữ nguyên các operation A–D và thêm cờ plugin_caps;
encoded envelope thật **1004 bytes**, dưới budget1024. MCP tool lấy extension
riêng rồi ghép operations/plugin_policy. Không fallback simulation khi host thiếu API.

**286 tests đạt trong8.37s**, Ruff sạch, `pip check` không có dependency lỗi.
Các test mới bảo vệ global index/FX slot, schema strict, metadata/value token,
stopped/Record/busy, deferred setter một lần, timeout không receipt, restore
conflict, optional display, Unicode/preflight/cursor, capability và standalone
embedding; SDK integration thực thi các tool plugin qua MCP subprocess mô phỏng.

## Kiểm thử plugin thật qua MCP stdio → loopMIDI → FL

- 3x Osc: channel1/global, slot-1, đọc đủ **114 parameter** qua cursor/budget.
- Fruity Balance: insert2, API slot0/UI Slot1, đọc đủ **2 parameter**.
- Parameter0 cả hai: fresh read → .625 → đọc độc lập → no-op → stale-token
  bị từ chối → restore → đọc lại khớp baseline; invalid index bị chặn.
- Lệnh ghi khi đang phát bị từ chối `playing`; không tự stop để sửa.
- FX slot9 trống trả valid=false. Sampler đã nạp sample cũng valid=false;
  không gọi getter plugin giả hoặc kết luận Sampler không phát âm.
- `fl_open_plugin` channel/mixer đều đã mở đúng editor, đối chiếu title bằng UI.
  Tool vẫn trả target_machine_verified=false, không tự xác nhận từ việc gửi lệnh.
- Native instrument/effect nạp bằng picker. Browser Channel presets/3x Osc:
  kéo **Bassline** vào đúng channel1, đọc lại tên/parameter qua MCP.

Sau khi Save As và mở lại E demo, smoke phát hiện parameter41 **Volume envelope -
Use envelope** và58 **Filter cutoff envelope - Use envelope** trả raw **-1.0**,
display `-100%`. Bản đầu từ chối cả trang vì giả định mọi value chuẩn hóa. Đã sửa:
read/list trả value=null, raw_value=-1, writable=false và reason rõ ràng; các
parameter khác tiếp tục đọc. Không clamp/đoán boolean. Live thử setter parameter41
nhận invalid_state và đọc lại state/token không đổi. Unit tests cho raw<0 và>1.
Smoke ghi/restore/phát đã chạy lại thành công với **controller cuối**, đủ116
parameter kể cả hai raw values, `plugin_smoke_verified=true`, `cleanup_errors=[]`.

## DSP và demo có nguồn âm

Bảo toàn trạng thái chưa lưu ban đầu bằng UI Save As
`.local/fixtures/phase-e-session-backup.flp`; copy D demo thành E validation trước
thử. Demo cuối lưu riêng **`.local/fixtures/phase-e-demo.flp`** và đã mở lại.
Pattern9 **E Audio Demo**,140BPM kế thừa grid/notes4/4/8 từ D clone; thay nguồn âm
qua UI, chỉnh mức cơ bản bằng tools C1/D trên bản sao:

| Channel | Nguồn có sẵn trong FL | Mixer | Peak insert khi solo |
|---|---|---|---|
| E Kick,0 | Sampler / Legacy Drums Vintage VT_Kick.wav | 1 | .54730 |
| E Bass,1 | 3x Osc / Channel presets Bassline.fst | 2 + Fruity Balance | .26331 |
| E Piano,2 | Sampler / Piano1 CHANGPIANOHARD_C5OGG.WAV | 17 | .31962 |

Đã unmute insert17 vốn bị mute trong fixture cũ. Solo từng channel bằng token,
phát và đo Master/insert tương ứng; restore từng solo bank. Phát cả ba: peak
Master cao nhất trong các mẫu lấy **.51643**, các insert đều có tín hiệu.
Đây là snapshot thử, không khẳng định peak tuyệt đối toàn bài hoặc đánh giá mix.

DSP test riêng trước nạp Bassline: solo bass, effect **Volume parameter1**
`.8 →0 →.8`, read-back và restore độc lập. Peak Master normal/restored khoảng
**.645395**. Meter có decay: các mẫu đầu sau gain0 còn tín hiệu; năm mẫu cuối
có max **9.5682e-8**, đạt ngưỡng1e-6. Bài test ban đầu yêu cầu mọi mẫu bằng0
thất bại; giữ evidence và sửa tiêu chí phần đuôi ổn định, không retry setter mù.
Tín hiệu trở lại khi restore, solo bank được trả về và không còn receipt chờ cleanup.

Chưa thu PCM, nghe thiết bị output hoặc render file; `audio_capture=false`.
Nạp stock assets chỉ đọc thư mục cài FL, không tải/cài plugin hoặc chép lại samples.
Kết thúc demo mở, pattern9, stopped, Record off,140BPM, vị trí0.

## Hồi quy, hash và evidence

Trên `.local/fixtures/phase-e-regression.flp`, bản sao baseline D, đã chạy thật:
`Smoke-Workflow.py --writes` (metadata3scope/solo/routing/steps/create/restore),
`Smoke-Live.py --writes --control-writes --channel-index2 --mixer-index17 --expect ...`.
Workflow verified, cleanup_errors=[]; inventory/fixture verified và sáu control
restore đạt; tempo140→140.125→140, play/stop đạt. Clone/Piano Roll không chạy lại
live trong E; unit/MCP hồi quy giữ nguyên và evidence D/C3 được bảo toàn.

- `.local/e-live/plugin-smoke-first.json`: default instrument/effect, ghi/restore/phát.
- `.local/e-live/plugin-smoke-reloaded.json`: full smoke cuối với Bassline và raw values.
- `.local/e-live/plugin-smoke-legacy-initial-error.json`: lỗi range trước sửa.
- `.local/e-live/demo-audio.json`: setup demo, readbacks, solo từng nguồn và meter samples.
- `.local/e-live/dsp-gain.json`: gain0/restore và peak tail; initial-decay.json giữ lần đầu.
- `.local/e-live/workflow-regression.json`, `b-c-regression.json`: A–D live regression.
- `.local/e-live/pytest-final.log`, `ruff.log`, `pip-check.log`, `pip-install.log`.
- `.local/e-audit.py`, `.local/phase-e-evidence.json`: audit tổng và live raw-value guard.

Controller cài khớp byte với `installer.controller_source()`:
SHA-256 `23aa625a97d2ec2e4e50de0296a6f11efdefa49134b1412e11e66a67d54a7268`.
E demo SHA-256 `a843ffa826e8b9bfc2eecd044a07cd05d4d8ae6027a3029f45709d0774bcac48`.
Audit xác nhận project gốc MCPtest, B/C1/C2/C3, D validation và D demo đều giữ
nguyên hash trước E; bản backup phiên đầu được giữ riêng.

E nghiệm thu trong phạm vi hai plugin/host này. Không xác minh mọi VST, project
automation, hidden preset/chunk identity, native undo, tự nạp plugin/preset,
audio capture/render hoặc host khác. Token metadata không phải stable instance ID.
Quy trình sử dụng và giới hạn chi tiết: [PLUGINS.md](PLUGINS.md).

# Nghiệm thu F — Arrangement và WAV thật / 0.8.0

## Code, cài đặt và tests

Thêm8tools, tổng51 (38MIDI,9Piano Roll,4artifact). F public API kiểm tra callable
và gate>=38. Extension discovery ba request giữ core capability frame1004bytes;
không giả định interface clip/save/render chưa xác minh. Installer nhúng thêm
arrangement runtime; script đã Reload thật, ready0.8.0/API45. Source cài khớp byte
với installer; SHA256:
`81c074ba995ba764a9fbcb9ad3d01f7cebfbab81148478d7f43f36527ed0c342`.

**319 passed,1 skipped trong9.17s**; Ruff sạch, pip check sạch. Symlink test bỏ qua
do quyền tạo symlink trên Windows hiện tại; không suy ra bảo vệ reparse path đã
được nghiệm thu live. Tests mới: strict schema/index/token/guards, no-op và native
toggle chỉ một lần, deferred read-back/timeout/restore conflict, bounded Unicode
pages, capability budget/standalone embedding, job TTL/path/hash, PCM16/24/32 và
WAV hỏng/silence/full-scale/rate/duration mismatch. MCP subprocess vẫn kiểm tra
tool registry/gọi thật với backend simulation được ghi rõ; artifact từ chối mode đó.

`Arrangement-Assist.ps1 read_arrangement` và `Artifact-Assist.ps1 collect-copy`/
`collect-render` đã chạy với host/output thật. Ba helper F/installer parse đạt.
Package editable0.8.0 đã cài; local config có FL_MCP_ARTIFACT_ROOT trên ổ M.
Không cập nhật entry client toàn cục ở bước F; cần restart để nhận tools mới,
và đồng bộ env nếu muốn root đầu ra của client trùng config JSON này.

## Live MCP và UI

- Mở `.local/fixtures/phase-f-validation.flp`, bản sao E demo giữ nguyên hash.
- Đọc project title rỗng, changed flag, PPQ96/ticks-per-bar384, selection-1/-1.
- Đọc Playlist metadata đủ phạm vi1..128 theo cursor, total=null/clips_available=false.
  Không đoán128 là tổng host; không có clip inventory qua MIDI.
- Trên Song đã có9bars: Song→Pattern→Song, independent read/no-op/stale-token
  conflict/restore; seek96ticks rồi restore0. Ghi khi đang phát nhận `playing`,
  Master có tín hiệu; stop/cleanup_errors=[]; mode và seek được khôi phục riêng.
- Probe ban đầu cho lỗi conflict khi dùng token lúc position đang chạy; đã đổi
  thứ tự guard stopped trước snapshot comparison và chạy lại smoke thành công.
- E plugin smoke đã chạy lại với controller F cuối: đủ114+2parameters, kể cả
  raw-1, write/no-op/stale conflict/read/restore, playing guard, cleanup_errors=[].
  Không chạy lại toàn bộ A–D live trong F; unit/MCP hồi quy giữ nguyên và evidence
  A–E cũ được bảo toàn. Piano Roll/clone không chạy UI lại trong F.

UI Playlist: chọn clip source **E Audio Demo**, pattern9. Picker/global current
pattern ban đầu khác dropdown clip, đã đối chiếu riêng. Paint9clips một bar trên
Track1, ở140BPM. Native length3455ticks/15424ms là giá trị host quan sát, khác
thời lượng WAV khoảng4,57ms; không cộng offset vào getter. Song mode rõ ràng,
Save As bản sao mới, collect hash, mở lại qua Open và xác nhận9clips/channels.

## Bản sao và WAV

- Copy: `.local/artifacts/ae8fdbd3d85e4ea4b714131cb129d1f8/project.flp`, **51.750bytes**.
  SHA256 `d83963d787bce7dc35554bb26956699ccbe33f2d439b3506c7accba88854cd69`.
- Render: `.local/artifacts/56f1f0add81c4deaa6256407486cb237/render.wav`, **2.721.784bytes**.
  SHA256 `d7c81d35993898e7ff1a059202096edff236804996eb48f9435fbcdac4624a46`.
- UI Full song,9bars,Cut remainder,WAV16-bit integer/stereo,split tracks và format
  phụ tắt, upload tắt, insert/master FX bật, dithering tắt; Audio Settings44100Hz.
  FL đã kết thúc export trước collect. Không chỉnh settings sample rate.

| Đo PCM từ file thật | Kết quả |
|---|---|
| Format | 44.100Hz, stereo,16-bit integer PCM |
| Frames / duration | 680.400 / **15,4285714286s** |
| Sample peak / dBFS | .2013244629 / -13,922069 |
| RMS / dBFS | .0281449043 / -31,012004 |
| Endpoint integer full-scale samples | 0 |
| Silence đầu/cuối, threshold1e-4 | 0s / 0s |
| Silence dài nhất | .00009070295s |
| Sáu numeric checks / audio_verified | Tất cả true / true |

Đây là đo PCM, chưa nghe đánh giá, LUFS/true peak hoặc xác nhận thiết bị output.
`content_matches_project_verified=false`, `target_machine_verified=false`: không
có API chứng minh active FL path hoặc sự tương ứng nội dung với file source.
Reopen/clip count/export settings được người vận hành computer-use quan sát riêng;
collector chỉ ràng buộc source hash và các tiêu chí số. Không kiểm chứng render
tail/selection khác, import audio, mọi plugin hay host khác.

## Bảo toàn và evidence

Audit `.local/f-audit.py` đọc host cuối và kiểm tra `.local/phase-f-evidence.json`:
11 project/bản sao baseline giữ hash (project gốc, B/C1/C2/C3, D/E và F validation),
source controller khớp script đã cài, FLP/WAV hash và PCM khớp evidence. Controller
cũ được installer backup. Kết thúc FL mở bản sao `project.flp`, Song mode,stopped,
Record off,140BPM,vị trí0,changed_flag0; không lưu đè fixture cũ.

Evidence mới `.local/f-live/`: `controller-final-install.json`,
`arrangement-song-smoke.json`, `arrangement-empty-smoke.json`, `plugin-regression.json`,
`copy-prepared.json`, `copy-collected.json`, `inventory-reopened.json`,
`render-prepared.json`, `render-collected.json`, `final-arrangement.json`,
`pytest-final.log`, `ruff-final.log`, `pip-check.log`, `pip-install.log`, `audit.log`.
Jobs cũ hết hạn sau3600s nhưng output/evidence giữ nguyên; tạo IDs mới để chạy lại.
Quy trình vận hành: [ARRANGEMENT.md](ARRANGEMENT.md).

# G1 — Plan, journal và demo nhiều đoạn / server0.9.0

## Phạm vi code và kiểm thử

Bảy tools plan/journal mới, tổng58. MIDI controller giữ nguyên0.8.0/protocol1,
source cài vẫn khớp `installer.controller_source()` và SHA256 F
`81c074ba995ba764a9fbcb9ad3d01f7cebfbab81148478d7f43f36527ed0c342`.
Không thêm public/private DAW API, REA hoặc dịch ngược. G1 sử dụng các API A–F đã
xác minh; server chỉ điều phối journal và các phép đọc lại, không tự chạy UI/DAW write.

**341 passed,1 skipped trong10.86s**, Ruff/pip check sạch. Symlink test cũ bỏ qua
do cấu hình Windows; không công bố đã thử live mọi junction/reparse condition.
Tests mới: strict plan/bounds/roles/layout/timebase, dependency/revision, pending
qua restart và không replay, failed checkpoint giữ pending/revision mới,
snapshot label/content, steps window16 và mismatch, so512notes không cộng nhầm
với score hiện có, hash/file hỏng, list pagination/discovery, save→render→review
pipeline với byte mẫu được đánh dấu unit-only. SDK subprocess nhận đủ58tools,
pure validate hoạt động, real workflow từ chối trong simulation.

`Song-Assist.ps1` và installer parse đạt; helper validate đã chạy. Config roundtrip
giữ MIDI/Piano/artifact/song env. Local root `C:\Projects\fl-studio-mcp\.local\songs`;
entry Codex hiện có đã đồng bộ FL_MCP_SONG_ROOT/FL_MCP_ARTIFACT_ROOT sang ổ M qua
CLI được [OpenAI Docs](https://learn.chatgpt.com/docs/extend/mcp?surface=cli) hướng dẫn.
Command/args và MIDI/Piano env giữ nguyên; config.toml được backup cạnh bản gốc,
đường dẫn backup ghi trong `.local/g-live/client-config-backup-path.txt`.
Entry trước/sau lưu riêng client-before.json/client-after.json. Package editable
0.9.0 đã cài; restart client để nhận tools và env mới.

## Journal thật và composition

Workflow demo **`243350a064ff4693b85e2ed0ffaa3d74`** dùng bản thử
`.local/fixtures/phase-g-validation.flp`, copy E demo giữ nguyên hash. Kế hoạch
16bars/4-4/PPQ96/120BPM, ba nguồn âm từ E: Sampler kick,3x Osc Bassline và
Sampler piano. Hợp âm và melody cùng piano channel. C1 điều chỉnh piano volume
.42/pan.1, mixer17 pan0; read-back/receipt lưu cùng evidence thao tác.

Mỗi pattern là4bars, slot10..13 mới. Begin được ghi trước external work; mở đúng
Piano Roll qua API và đối chiếu UI, read score trống, append có checkbox xác nhận,
collect→chạy read độc lập→collect receipt. Từng pattern checkpoint so nốt với
plan sau chuẩn hóa C3 và đọc grid qua windows16:

| Pattern | Bass notes | Piano notes | Kick steps bật |
|---|---:|---:|---:|
| 10 G Intro | 8 | 12 hợp âm | 8 |
| 11 G Main | 32 | 28 hợp âm/melody | 16 |
| 12 G Variation | 32 | 28 hợp âm/melody đảo hướng | 20 |
| 13 G Outro | 8 | 16 hợp âm/melody giảm velocity | 6 |

Tổng164notes,50kick grid bits; score lớn nhất32notes. Giới hạn512 được unit-test,
không phải kết quả live512. Không xóa score/clip hoặc ghi đè pattern cũ. Thử ghi
64steps một lần nhận response_too_large trước apply; đã chia thành4windows16
với token/đọc lại riêng, giữ evidence lần từ chối. Journal không hứa transaction
rollback toàn bài hoặc receipt native bền qua load.

UI đặt bốn clip nối nhau trên Track1, bắt đầu bars1/5/9/13 và kết thúc đầu17.
Native Song length6143ticks/31995ms; getter giữ raw/inclusive tick như F, WAV32s.
Save As vào job mới, collect, Open đúng full path và quan sát4clips/instruments;
reopen checkpoint kiểm tra metadata/voice/mix/length/clean state. Clip đúng thứ tự
là bằng chứng UI riêng, `target_machine_verified=false` không đổi.

Smoke journal thực đóng/mở MCP subprocess giữa begin và status; list tìm lại ID,
recover observe giữ pending/retry_permitted=false, abandon không sửa DAW hoặc
xóa output. Kết quả cuối ở `song-smoke-final.json`; journal test được giữ riêng.

## FLP và WAV thật

- FLP: `.local/artifacts/0d6ab7a0c7db4a808bd2f1607580b03c/project.flp`.
  SHA256 `a1d31ec4f4b522e29d43a4b2882657493d5c08496e9ec685c0f2d5adf01d93da`.
- WAV: `.local/artifacts/6af6d9ad2eae4daeb2433a8cdcd61f66/render.wav`.
  SHA256 `6e2b0703ac16c7b1ea9b87553737e7fc5f73ef56cfd9f8ca5a0966c5b4fca7a4`.
- Export UI Full song,16bars/32s,Cut remainder,WAV16 integer/stereo; split/extra
  formats/upload tắt, insert/master FX bật,dithering tắt. Render đã kết thúc trước
  lúc collector hoàn tất; UI xác nhận dialog đóng.

| Đo WAV | Kết quả |
|---|---|
| Rate/channels/depth | 44.100Hz/stereo/16-bit integer PCM |
| Frames/duration/bytes | 1.411.200 /32.0s /5.644.984 |
| Sample peak/dBFS | .1728515625 /-15,246534 |
| RMS/dBFS | .0176364035 /-35,071799 |
| Endpoint integer full-scale | 0samples |
| Silence đầu/cuối / dài nhất | 0s/0s /.001156463s |
| Sáu checks / audio_verified | Tất cả true /true |

Collector không đo LUFS/true peak và không chứng minh nội dung audio tương ứng
active project. Review ban đầu ghi listening=not_assessed/awaiting_listening.
Sau khi nghe WAV, người dùng trả lời **“Nghe đạt yêu cầu demo”**. Đã checkpoint
listening=passed từ phản hồi thật, workflow **completed/revision23**, pending=null.
Nguồn đánh giá là operator attestation, listening_machine_verified=false; field
audio.listened=false của collector mô tả lượt đo PCM trước đó, không bị sửa thành
nghe tự động. Đạt PCM và đánh giá nghe của người dùng là hai bằng chứng riêng.
Không tự tăng gain/mastering để thay thế đánh giá nghe.

## Hồi quy và bảo toàn

Trên bản sao G1 đang mở, lần lượt chạy thật:

- `Smoke-Plugins.py --writes --playback`:114+2parameters, raw-1 vẫn đọc được,
  write/read/no-op/conflict/restore/playing guard, cleanup_errors=[].
- `Smoke-Arrangement.py --writes --playback`: metadata1..128, mode/seek/restore,
  playing guard, cleanup_errors=[].
- `Smoke-Workflow.py --writes --empty-pattern14 --route-source1 --route-destination2`:
  metadata3scope, solo, route/send/cycle guard, steps3channel, create/restore;
  workflow_verified=true, cleanup_errors=[]. Slot8 của fixture đã là D Groove,
  lượt đầu bị từ chối đúng; giữ JSON initial, chuyển sang slot14 đã trống.
- `Smoke-Live.py --inspect --writes --control-writes --channel-index2 --mixer-index17`:
  read/inventory/tempo/playback và6control/restore verified. Lượt đầu thiếu env MIDI
  bị port_missing; nạp exact env từ config rồi chạy thành công. Không dùng manifest
  B cho G demo có inventory khác; đây là hồi quy cấu trúc/controls, không fixture B.

C3 đã chạy mới8score read/write/verify trong composition; edit/delete/restore
Piano Roll và clone không chạy live lại trong G1, giữ unit/MCP/evidence cũ.
Sau các test, Open lại source copy không lưu trạng thái thử; FL cuối Song mode,
stopped/Record off,120BPM,vị trí0,changed_flag0. Native receipt cũ mất khi load;
journal vẫn giữ tham chiếu với `receipt_references_verified=false`.

`.local/g-audit.py` / `.local/phase-g-evidence.json` xác nhận controller unchanged,
58tools, journal/hash chain/plan, native state/voice bindings, output PCM/hash,
14tệp gốc/fixture/output trước G giữ nguyên hash (gồm cả FLP/WAV F). Bản G validation
không bị lưu đè. Logs/raw MCP inputs/results nằm trong `.local/g-live/call-*.json`;
smoke JSON/stdout/log, pytest-final.log,ruff-final.log,pip-check.log,pip-install.log,
config-roundtrip.json,audit.log và audit.stdout.json cùng thư mục.

G1 còn giới hạn một host/stock instruments đã thử, UI execution/identity,
checkpoint không nguyên tử, không auto retry/undo, chưa chỉnh plan/redo bước đã
verified trong cùng journal. Không có automation API, tự nạp VST hay LUFS/true peak
mới. Quy trình/schema/recovery: [SONG_WORKFLOW.md](SONG_WORKFLOW.md).

# G2 — Phép đo audio và render giữ đuôi / server0.10.0

Nghiệm thu pilot ngày23/10/2026 trên cùng FL26.1.7.5654/API45. Không đổi controller
0.8.0/protocol1, không thêm native operation. Có60tools, gồm hai tools mới
`fl_audio_analysis_capabilities` và `fl_analyze_render`. Venv đã cài package0.10.0;
entry Codex/local config giữ nguyên executable ở ổ M và toàn bộ MIDI/Piano/roots.
Restart client để nhận tool registry mới; không cần reload controller.

## Engine và phép đo

- `imageio-ffmpeg==0.6.0`, wheel Windows PyPI có binary FFmpeg7.1 essentials Gyan.
  Không có FFmpeg trên PATH trước khi triển khai; bộ đo không giả định công cụ sẵn có.
- Probe thật `-version`, `-h filter=loudnorm`; executable87638016bytes, SHA256
  `2ce797a0f88d7f067180338fb227f7b1928ea727bd9a4d7a1d022f7c52af71a3`.
- Một pass dynamic loudnorm xuất null, lấy input stats; không normalize file.
  Hash/source/engine kiểm tra trước/sau; subprocess không shell/stdin/window,
  timeout120s, log64KiB. Input PCM <=600s/512MiB, output report riêng analysis.json.
- Tín hiệu tổng hợp24-bit/48kHz/4s: mono1kHz peak−20dBFS, stereo năng lượng
  tăng3,01LU, amplitude gấp đôi tăng6,02LU, silence trả null và tín hiệu12kHz
  phaseπ/4 có true peak cao hơn sample peak khoảng3dB. Bảy sanity checks đều đạt.
  File/report giữ trong `.local/g2-live/reference/`; chưa chứng nhận EBU conformance.

WAV G1 được phân tích sau TTL bằng đường riêng cho **archive đã collect**:
không sửa expires_at, job result, journal hay audio. LUFS-I−33,22, TP−15,23dBTP,
LRA6,2LU. SHA256 vẫn `6e2b0703ac16c7b1ea9b87553737e7fc5f73ef56cfd9f8ca5a0966c5b4fca7a4`.
G1 review đã completed giữ nguyên, không gắn ngược measurement mới vào lịch sử.
Review mới có thể đính kèm report khớp hash; vẫn cần listening passed riêng.

## Bản sao và export FL thật

Save As qua UI vào project job `d776551731bd43be8af05424da8b0c53`, rồi Ctrl+O
mở lại đúng đường dẫn và đối chiếu4clip/16bars/3channel. Source FLP56953bytes,
SHA256 `4564d2e415744e37f887d776b7b9b8670bf974ee88468f4d877ac0a1fb1bf830`.
Native Song120BPM, length6143ticks/31995ms, stopped/Record off, changed_flag0,
selection−1/−1, position0. Mọi prepare/collect mới hoàn tất trong TTL3600s.

| Profile / render job | Frames / giây | LUFS-I / dBTP / LRA | SHA256 |
|---|---|---|---|
| Cut / `61ba690c1950428b8d77a5a0390e6a1d` | 1411200 / 32,000 | −33,22 / −15,23 / 6,2 | `8dc85b6b432e7adddf7b5e0911a6ea80be113e5d9bfe9fae44fa5c399fe08be7` |
| Leave / `4d86c65486c44f5285c5fc3beff00dc9` | 1610798 / 36,526032 | −33,21 / −15,23 / 6,3 | `83a379d6c11ab89a952c5f3bf62e2391a17dde4d8a010428a12095aa30e8260e` |

Cả hai Full song, WAV16-bit integer/stereo44100Hz, insert/master FXon,
split mixer/extra formats/upload/dithering off. Tail setting quan sát trực tiếp
trước Start; không suy ra mode từ duration. Cut vẫn giữ tolerance50ms, Leave
max_tail10s/max_silence5s; cả sáu criteria đều true, không sửa expectation sau export.

Leave dài thêm4,526032s so với Cut. Đọc riêng đoạn sau32s có sample peak0,000823975,
RMS0,000124062: phần ngân rất nhỏ nhưng có tín hiệu vượt threshold1e-4; trailing
silence1,088662s. Không suy ra tail hoàn chỉnh hoặc bản mix nghe đạt từ số đo này.
Hai WAV G2 `listened=false`, chưa có nhận xét nghe riêng; không tái sử dụng lời
duyệt G1. `content_matches_project_verified`, target identity và tail mode machine
verification vẫn false. Native length có last tick inclusive, delta so với native
là4,531032s; không cộng5ms vào API để làm số đọc khác đi.

## Kiểm thử và bảo toàn dữ liệu

- **372 tests đạt/1 skip** (tạo symlink không khả dụng trên Windows), Ruff/pip check sạch.
- Tests có parser finite/null/ambiguous output, timeout/log bounds, engine thiếu,
  file đổi, archive TTL, manifest/report size, default manifest F/G1, tail bounds,
  config env, MCP schema/tool registry và workflow review có/không analysis.
- `Smoke-Audio.py` qua SDK stdio thật nhận60tools, capabilities native, đo3jobs,
  đọc arrangement trước/sau khớp, không DAW writes. Hai analysis jobs G2 và G1
  archive đã thực chạy; không dùng WAV/FLP mẫu unit làm bằng chứng FL.
- PowerShell helpers parse sạch; CLI analysis đã chạy thật. Controller installed
  khớp source byte-for-byte, SHA256 vẫn81c074ba…0c342. Không cần chạy lại native
  setters/Piano writes trong G2 vì không đổi controller; giữ live evidence G1.
- `.local/g2-audit.py` → `.local/phase-g2-evidence.json`:16file gốc/fixture/FLP/WAV
  cũ giữ hash, G1 journal/status/hash chain khớp toàn bộ biên bản trước, job results
  G1 không đổi, config roundtrip/entry global giữ nguyên. Native cuối clean/stopped,
  Record off/Song120BPM/position0; source copy G2 đang mở.

Raw calls/result: `.local/g2-live/*.json`; smoke, reference, tests.txt,lint.txt,
pip-check.txt cùng thư mục. Job outputs nằm `.local/artifacts/<job-id>/` với
project.flp hoặc render.wav và analysis.json. Hướng dẫn: [AUDIO_QUALITY.md](AUDIO_QUALITY.md).

G2 chỉ whole-song cut/leave và engine đã thử trên một host. Wrap/selection raw,
float WAV, các VST khác, chỉnh loudness mục tiêu và automation vẫn cần xác minh
ở bước sau; không công bố như capability hiện có.

# G3 — Render selection/loop và probe tương thích / server0.11.0

Ngày24/10/2026, cùng Windows/FL26.1.7.5654/API45. Đã cài server0.11.0,61tools;
controller0.8.0/protocol1 giữ nguyên. Một tool mới `fl_prepare_selection_render`,
tail `wrap`, CLI/helper/schema, probe read-only và guard journal whole-song.

## Nguồn và selection được quan sát

- Whole-song source job `653910a6e0244cd58a30de1651402ea0`,56953bytes,
  SHA256 `b4e10fea74d3ed3673584ebffc991fd7a1433bec4dd787941bb4bd45c77bd9a2`.
- Source có selection job `f52fb8805e5e46779a2f5f0cbbaf7a91`,56963bytes,
  SHA256 `31a89fb1d66bf5d4ff40bac37fc56233980ec626dbe084bfdcf4e6e907da2f0f`.
- Hai nguồn đều Save As vào path mới rồi mở lại. Không Save lên nguồn đã collect.
  Chọn G Main/pattern11 qua API có kiểm tra expected current13/name, chọn clip theo
  source bằng Shift+C, Ctrl+Enter chọn time, đối chiếu bars5–9. Khi dirty1 đã tạo
  copy job mới; save/reopen selection trả clean0, raw1536..3072 và position1536.
- Probe toàn bộ16bars có raw0..6144, PPQ96/ticks_per_bar384. Khớp tick trên host
  này, chưa thử PPQ khác; server vẫn dùng raw + operator duration, không tự đổi giây.
- FL export hiện **Song selection, Length4bars, Total time0:08**. Whole-song source
  mở lại không selection, native6143ticks/31995ms, Full song16bars/0:32.

## WAV thật và phép đo

Tất cả stereo44100Hz, split/extra formats/upload/dithering off, insert/master FXon.
Tail/scope/bit-depth được quan sát trước Start, không suy setting từ duration.
Mỗi file có job/path riêng, không overwrite; tất cả sáu tiêu chí PCM đều true.

| Scope/tail | Render job | Bit | Giây | LUFS-I / dBTP / LRA |
|---|---|---:|---:|---|
| Selection cut | `e24c9388853f42d5851cb3cc530e3f92` | 16 | 8,000 | −33,52 / −15,43 / 0,4 |
| Selection wrap | `de511af9c8584f3a8ce5f3928681e7ac` | 24 | 8,000 | −33,52 / −15,42 / 0,4 |
| Selection leave | `be4c548506c3409391d0abd3ac8e5968` | 24 | 14,609365 | −33,44 / −15,43 / 1,8 |
| Whole song wrap | `52a013e474544a2a9e16cbe0e1a99e67` | 16 | 32,000 | −33,22 / −15,23 / 6,2 |
| Whole song cut | `e6a68b5ca94c4b7e9407dca9623d0dfc` | 16 | 32,000 | −33,22 / −15,23 / 6,2 |

SHA256 theo thứ tự bảng:

```
391dfbbbdbe4ca0c35babfb801dc0cc34d49a45298843e83824376b84068b191
f3fd3d243ea9cb9fa8a5ae219bc30043c5b92542ada3f6a33d1a8c4cdf520e6e
82bf8f6ce6361e5f910bff41e5e64081a84b8fb60fd23175667245259f8ef18e
048c4fe87f58a1a66a790b74b22d7ef284cf5271996afbad87974d826d554f2f
45a3cf7af6c44190f83a968ccc0b36c5a1f5ac0c360d72167f0f3eb8cdfc2919
```

Selection leave dùng expected8s/max_tail10s/max_silence5s trước render; phần tăng
6,609365s, trailing silence2,248141s, đạt cận đã đặt. Không sửa kỳ vọng để cho pass.
Whole song giữ tolerance50ms vì native length inclusive last tick. Integer24-bit
thực tế được wave module/collector/FFmpeg đọc; menu FL32-bit là float nên hướng
dẫn prepare đã sửa chỉ chọn16/24-bit. Thư viện vẫn nhận integerPCM32 tổng hợp,
không công bố FL có tùy chọn integer32.

Hai `Smoke-Audio.py` SDK sessions đo3selection+2song jobs, nhận61tools và đọc
arrangement trước/sau khớp. Cùng FFmpeg7.1/hash đã xác minh ở G2, đọc input stats,
không normalize. Report riêng analysis.json; không sửa lịch sử G1/G2. Các file mới
đều `listened=false`, `mastering_approved=false`; duration không chứng minh loop
liền mạch, scope/tail/active source machine verification vẫn false.

## Tương thích và guards

`Probe-Compatibility.py --channel 0 --channel 1 --channel 2 --effect 2:0 --effect 17:0`
chạy đọc metadata/parameters thật:

| Target | Quan sát |
|---|---|
| Channel0 E Kick / Sampler | MIDI plugin API không cung cấp; vẫn là nguồn phát âm đã thử |
| Channel1 E Bass / 3x Osc | 114params,112normalized,2raw−1; inventory đầy đủ, metadata ổn định |
| Channel2 E Piano / Sampler | MIDI plugin API không cung cấp |
| Mixer2slot0 / Fruity Balance | 2params normalized, inventory đầy đủ, metadata ổn định |
| Mixer17slot0 | Trống; không đoán plugin |

Report không load preset/plugin/editor, không parameter write/render; cờ
write_tested/render_tested false. Đây không phải ma trận mọi VST/host. Có cận16refs,
128params mặc định/256 tối đa; pagination theo returned/next_start, phát hiện drift
hoặc page không tiến triển, giữ raw ngoài0..1 và không ghi lên các giá trị đó.

Live negative tests với source selection sạch: token sai bị từ chối “context changed”,
whole-song bị từ chối khi còn selection. Không cấp job mới/không đổi state sau
hai lượt từ chối. Unit journal cũng từ chối render selection ở checkpoint cả bài,
giữ pending để xem lại thay vì báo workflow hoàn tất sai.

## Hồi quy và bảo toàn

- **390 tests đạt,1 symlink skip**, Ruff/pip check và cú pháp PowerShell sạch.
  Tests phủ default F/G1/G2, wrap duration, selection duration/token/dirty guard,
  scope schema, workflow, compatibility pagination/truncation/raw/drift.
- Package0.11.0 cài thành công bằng build isolation chuẩn. Lượt thử thủ công
  no-build-isolation thiếu bdist_wheel đã thất bại; không đổi workflow installer.
- `.local/g3-audit.py` → `.local/phase-g3-evidence.json`:61tools/API45, source/WAV
  hash/PCM, report audio, guards, config roundtrip và toàn bộ evidence trên.
- **29file trước G3 giữ nguyên hash**, gồm FLP/WAV/manifest/analysis cũ, journal G1
  và local config. G1 status/hash chain khớp trước, completed/revision23 vẫn giữ.
  Controller installed byte-for-byte bằng source, SHA25681c074ba…0c342.
- Global entry flstudio-phase-a vẫn executable ổ M, giữ MIDI/Piano/FFmpeg/roots
  như trước. Restart MCP client để nhận61tools, không cần reload controller.
- FL cuối source whole-song G3, Song120BPM, stopped/Record off,position0,clean0,
  selection−1/−1. Export cuối Cut/16-bit như đầu lượt. Không lưu đè file đã collect.

Raw calls, source guards, compatibility, hai audio-smoke JSON, test provenance,
lint/pip outputs và release source hashes nằm `.local/g3-live/`; outputs ở
`.local/artifacts/<job-id>/`. Một lượt collect trước khi Start báo file chưa tồn
tại; sau khi quan sát và Start, collect thành công.
Không coi job prepared hoặc lỗi collect ban đầu là đã render.

Tại thời điểm audit kỹ thuật G3: chưa nghe duyệt loop, chọn loudness đích, thử tempo map/PPQ
khác/float WAV/VST bên thứ ba hoặc chứng nhận EBU. Không tự tăng gain hay tự gắn
nhận xét G1 cho WAV mới. Quy trình tiếp theo: [RENDER_PROFILES.md](RENDER_PROFILES.md).

## Bổ sung24/10/2026 — Người dùng nghe duyệt loop G3

Người dùng xác nhận trực tiếp: “xác nhận loop đã nghe và ok”. Nhận xét áp dụng
cho loop đã liên kết ở lượt trước: selection Wrap8s/24-bit/stereo44100Hz, render
job `de511af9c8584f3a8ce5f3928681e7ac`, WAV SHA256
`f3fd3d243ea9cb9fa8a5ae219bc30043c5b92542ada3f6a33d1a8c4cdf520e6e`.

Biên nhận riêng: `.local/g3-live/listening-user-approval.json`; kiểm tra lại hash
WAV khớp kết quả collect trước khi ghi nhận. Đây là đánh giá nghe của người dùng,
không phải phép đo tự động hoặc nhận xét chi tiết riêng về điểm nối loop.
Giữ nguyên các cờ tại thời điểm collect/analysis và audit kỹ thuật ban đầu.
Lời duyệt này không áp dụng cho WAV Leave, Cut hoặc whole-song khác và không
chứng nhận mastering, target identity, tail/scope hay loudness tiêu chuẩn.

# G4 — VST3, PPQ và tempo map / server0.12.0

Ngày24/10/2026, Windows/FL26.1.7.5654/API45. Server0.12.0 cài thành công,
61tools; controller0.8.0/protocol1 và MIDI/Piano/FFmpeg/config giữ nguyên.
G4 thêm bounded parameter offset probe, explicit parameter roundtrip/report,
tests và ma trận hỗ trợ: [COMPATIBILITY.md](COMPATIBILITY.md).

## Plugin thật và phạm vi kiểm chứng

- Nạp bằng UI trên bản sao: **Serum2.1.5 VST3/Init** thay E Bass ở channel1,
  giữ notes/pattern/route Insert2; **ValhallaSupermassive5.0.0 VST3/Default/Gemini**
  vào Insert2slot1 sau Fruity Balance. Không cài plugin mới hoặc đổi license.
- Host khai báo4240parameter cho mỗi VST. Đọc0..255 và4096..4239, metadata trước/
  sau ổn định; complete_inventory=false. Các mục cuối có MIDI Channel Aftertouch.
  Không suy bank này thành số control thật hoặc đã thử mọi parameter.
- Serum Main Vol/index0 và Supermassive Mix/index0:0.5→0.375→0.5. Setter một lần,
  independent read, verified receipt restore và independent read khớp baseline.
  Lượt cuối trên PPQ192 cũng passed. Report giữ receipt trước restore bằng checkpoint.
- Smoke-Plugins.py đã bỏ giả định bank<=4096 và dùng probe bounded; lượt read-only
  thật với hai VST/32mục mỗi target passed, inventory vẫn partial, không tự gắn write test.
- Chọn sai plugin name bị từ chối ở checking, write_tested=false, không setter/
  restore; recovery read vẫn0.5. Lượt đầu SDK bọc lỗi trong TaskGroup làm thông báo
  chung; đã sửa CLI giữ nguyên lỗi guard cụ thể và thử lại report mới, exit2 đúng.
- Native plugin identity vẫn dựa metadata/token/session, không là instance ID.
  File version + SHA256 binary được ghi trong audit, không dịch ngược binary.

## Project/source copies

Mỗi project được Save As đường dẫn mới; các nguồn dùng render đều mở lại đúng
path và đối chiếu UI trước prepare. Không Save lên file đã collect.

| Nguồn | Job | SHA256 |
|---|---|---|
| G4 baseline stock/PPQ96 | `3dc6e66c6a5a4bb7a4c1c8ecd6651869` | `0036f37bd3090ce011c8e2a1c58054ca17a86673f7741dec5b3130f83ac2b8f9` |
| VST3/PPQ192/120BPM | `5e876dcdb2a142e7a18c1f31db10f2e2` | `4083c910b8100f9bf0114f7eaa37b9435ac83b943c72ff6f29fee2d112653679` |
| VST3/PPQ192/tempo ramp | `ec2cb8c5a8064b4fb17c50c89f2a441a` | `ba907a13be332ae7c4f0ff54e5c363228fa0f581f632f49ea9eba31fdd04df84` |
| Ramp + selection5–9 | `c7ff5fc766984b1480541d8ee85f29e4` | `b9184f6fa453610900e19282743c24add2126346834c5fa78fa41c1cfa96b813` |

UI Project PPQ96→192; native ticks_per_bar384→768, song6143→12287ticks.
Không đổi note data qua API trong G4, chưa kiểm thử C3 note writes ở PPQ192.
Tempo automation tạo bằng UI: điểm đầu120BPM/bar1 và điểm cuối160BPM/bar17,
đường cong thẳng. UI chọn5–9 trả130BPM ở vị trí đầu; raw selection3072..6144,
source mới lưu/mở lại giữ selection và changed_flag0.

## WAV thật

Tất cả Cut remainder/WAV16-bit integer/stereo44100Hz; insert/master FXon,
split/extra formats/upload/dithering off. Không normalize hoặc đổi mix.

| Profile | Render job | Frames/giây | LUFS-I/dBTP/LRA |
|---|---|---|---|
| Whole120BPM/PPQ192 | `38b5f8e4aa504395aa10e8e9dbfb8ed3` | 1411200/32.000000 | −32.88/−14.51/4.6 |
| Whole tempo ramp | `222ab7a28f1d49efa4dc609631819224` | 1217945/27.617800 | −32.70/−13.89/4.6 |
| Selection5–9 trong ramp | `5fb115a324dd4aad9ea175444e903b43` | 313747/7.114444 | −31.64/−14.35/0.8 |

WAV SHA256 theo thứ tự bảng:

```
3ccb76785a98ad89868ebc4707b5e1aee2c0b30357695a83accc583e626f3a84
f14e2b5a0ba22deff03e34a3e9f0f0b47dfc3b121afed18197e2285c1c303757
a166d693d2657f7349fead817c481990e7080b72a07dc9363d05de209a275ebb
```

Cả6PCM checks đều true. Native whole120BPM31.997s/ramp27.616s, WAV nằm trong
dung sai50ms. Selection expectation7.114365326757296s được tính trước từ fixture
đã đặt bằng UI:16beats,130→140BPM,96×ln(140/130). Sai số WAV79microseconds;
không sửa expectation theo file đã xuất. Server vẫn duration_source operator,
raw selection/token, không tự tính tempo map từ BPM hiện tại.

UI export hiển thị Full song16bars/0:32, ramp16bars/0:28, selection4bars/0:08.
Số giây nguyên ở UI không có độ chính xác của collector; không dùng8s làm kỳ
vọng chính xác cho selection ramp. Quan sát này và WAV cụ thể không chứng minh
quy tắc làm tròn UI hay tempo-map API tổng quát trên mọi project/host.

FFmpeg7.1/engine hash như G2/G3; report analysis riêng, file/source fingerprints
khớp. Cả3WAV mới listened=false/mastering_approved=false. Không chuyển lời duyệt
G3 sang G4, không chứng nhận EBU, tail completeness, source identity hay nội dung.

## Tests, cài đặt và bảo toàn

- **417tests đạt/1symlink skip**, Ruff/pip check sạch. Tests mới phủ offset bank
  lớn/cuối bank, input/index nghiêm ngặt, metadata drift, name/value/playing guards,
  checkpoint/read-back/restore, timeout/unknown/quantization/conflict không retry.
- Package0.12.0 cài qua build isolation, no-deps; controller installed vẫn khớp
  source byte-for-byte. Không reload controller hoặc đổi transport/config.
- **73file được bảo vệ giữ hash**, gồm artifacts/song journal/evidence G3, config
  local/global và controller. G1 journal vẫn completed/revision23 và toàn status
  khớp trước G4. Thêm4nguồnFLP/3WAV riêng, không ghi đè nguồn đã nghiệm thu.
- FL cuối mở lại whole-song source ramp `ec2cb8c5a8064b4fb17c50c89f2a441a`:
  clean0/stopped/Record off/Song/position0, PPQ192, selection−1/−1. Những lần
  roundtrip làm dirty đã restore giá trị rồi mở lại nguồn lưu, không Save lên nó.
- `.local/g4-audit.py` kiểm tra files/config/controller/manifest/PCM/analysis/
  roundtrip/guard/journal; kết quả `.local/phase-g4-evidence.json`. Logs/raw calls,
  probe reports, tests.txt/lint.txt/pip-check.txt ở `.local/g4-live/`.

G4 hoàn tất phạm vi pilot/ma trận đã mô tả. Host khác, mọi VST/parameter, project
lớn, C3 ở PPQ192, float WAV, automation CRUD và loudness đích còn ngoài nghiệm thu.
REA không cần cho các câu hỏi đã giải quyết bằng public API/UI/probe trong G4;
nhánh R vẫn tùy chọn. H1/H2/H3 tiếp tục độ bền, đóng gói và nghiệm thu1.0.

---

# H1 — Độ bền và phục hồi, 24/10/2026

Server **0.13.0**, **63 tools**; controller **0.8.0/protocol1**, FL26.1.7.5654/API45,
Windows x64/Python3.10.11 như G4. Cài package thật và MCP stdio thật đã xác minh.
H1 triển khai xong phần code/probe; nghiệm thu **có giới hạn vận hành**, chưa phải
restart không giám sát hoặc release1.0. Hướng dẫn: [RELIABILITY.md](RELIABILITY.md).

## Thay đổi và tests

- Thêm `fl_connection_status` không gửi MIDI và `fl_reconnect` chỉ đọc handshake.
  Diagnostics phân biệt chưa gửi/response/rejected/read_failed/unknown, giữ tối
  đa16 unknown writes và tổng số trong process; đọc/reconnect không xoá uncertainty.
- Nhả handle/lease sau timeout, malformed response hoặc driver I/O. Không gửi
  request đã hết deadline lúc mở cổng xong. Không retry setter; không nhận reply
  trễ thành kết quả request mới. Conflict sau setter được xem là unknown.
- Song journal/artifact manifest/analysis/Piano metadata flush/fsync trước replace.
  Không auto promote temporary hoặc auto sửa canonical hỏng; không migrate file cũ.
- **445 passed, 1 skipped** cả từ source và package đã cài; skip là symlink Windows
  không có quyền tạo trong bài test. Ruff và pip check sạch. Có fault tests cho
  flush/replace, process chết trước replace, journal pending/revision/corruption,
  late reply, partial driver failure, thread serialization, diagnostics và MCP tools.
  Đây là lỗi giả lập trong tests, không dùng làm bằng chứng FL thật.

## Ca FL thật và process thật

| Tình huống | Bằng chứng và kết quả |
| --- | --- |
| Mất reply ghi | Backend test bỏ đúng1 reply của FL sau setter channel0/E Kick pan0→0.125. Client timeout một lần, nhả lease, diagnostics unknown; chỉ1 frame ghi được gửi. Lần đọc native mới thấy0.125; lệnh mới có expected value đưa về0, đọc lại đạt. |
| Driver I/O loss | Inject OSError trên đường nhận của handle MIDI thật. Client nhả handle/lease; reconnect đọc FL thật đạt, unknown write trước đó vẫn còn. Không phải unplug MIDI vật lý. |
| Duplicate ID | Gửi lại đúng frame/ID trong deadline/session/cache của controller. Hai response bằng nhau, cùng receipt; FL pan0.25, restore receipt và đọc về0. Không suy rộng exactly-once qua eviction/restart. |
| Hai process | Helper Python thực giữ lease/cổng; client thứ hai nhận bridge_in_use, send_attempted=false. Kill đúng helper do test tạo; client thứ hai đọc state được sau đó. Không kill FL trong harness này. |
| MCP process crash/journal | Server riêng, song root riêng; create/begin lưu revision2/pending rồi kill đúng server. Canonical/hash còn nguyên. Server mới đọc status được khi FL offline; recover observe offline thất bại, không sửa journal. Sau host trở lại, recover observe lên revision3, giữ pending, retry_permitted/daw_changed/files_deleted=false. |
| Project reload | Mở lại cùng bản H1 đã lưu; MCP đang giữ kết nối đọc state mới được. Receipt cũ edit_not_found, plugin token cũ conflict. |
| Project switch | Bản thử tải73pattern→bản nền9pattern; plugin vẫn Serum2 nhưng token cũ bị chặn. Native final clean0/stopped/Record off, Song/position0, PPQ192, selection−1/−1. |
| Tải bounded | Tạo64pattern slots100..163, mỗi pattern16step. Native đọc độc lập trước save và đủ1.024step sau mở lại copy. Phân trang trả đủ73pattern, follow next_start; khôi phục pattern lựa chọn. Chọn pattern làm dirty nên mở lại bản nền, không Save đè copy. |

Lệnh ghi bị mất reply và journal bị kill là **hai ca riêng**. Ca journal kill xảy
ra sau begin, trước external DAW work; không tuyên bố đã kiểm thử kill server ở
giữa mọi setter/native callback. Tests controller hiện có kiểm tra duplicate,
cache bounded, guards và project load; controller không đổi trong H1.

## Restart: kết quả đạt và vấn đề còn mở

Một lần thoát FL qua UI đã xác nhận không còn cửa sổ, MCP read timeout sau3s và
status vẫn trả được local diagnostics/ports_closed/lease_released. FL mở lại,
native handshake timeout: UI cho thấy **output Requests và Responses cùng102**,
script gắn output Requests. Bỏ gán output Requests về`---`, để Responses102,
capabilities/state/reconnect đạt; receipt/token trước restart bị từ chối.

Lượt thoát tiếp theo làm các controller/MIDI unload nhưng vẫn giữ cửa sổ FL,
dù client đã nhả handles/lease; Alt+F4/FileExit chưa kết thúc được. Không có
Script output lỗi để quy nguyên nhân; không kết luận do plugin hay MCP. Người
dùng đã đóng/mở lại FL. UI sau đó lại có hai output102; sửa routing qua UI lần
nữa mới handshake đạt trên package0.13.0/63tools/API45. Không sửa/cài lại native
controller, không can thiệp registry và không dùng API riêng.

**Chưa xác định vì sao mapping trở lại, chưa nghiệm thu việc giữ mapping qua
restart hoặc thoát/reconnect unattended.** Hai vấn đề vận hành được chuyển rõ
sang H2/H3 để điều tra và khép trước1.0; không đánh dấu các report available=false
là thành công. Sau sửa routing cuối, mở lại copy tải và switch về bản nền đều
có kết quả native đúng. Người dùng không cần giữ các pattern tải trong project
đang mở; chúng vẫn còn trong file thử riêng.

## Bảo toàn và giới hạn

- **152 file cũ giữ nguyên hash**, gồm mọi artifact/song journal/evidence G3/G4
  có trước H1, local/global MCP config, installed controller và Piano state cũ.
  G1 vẫn completed/revision23, toàn bộ status khớp biên bản G1 trước đây.
- Controller installed khớp source byte-for-byte, SHA256
  `81c074ba995ba764a9fbcb9ad3d01f7cebfbab81148478d7f43f36527ed0c342`.
- Hai nguồn mới: nền `8e53556ba5c0432084e4582e99221267`/72126bytes/SHA
  `369b8f474771347aa24a56ee942cb1cd6e899a2147ee25a62a16c6973631a078`;
  tải `5980251b945a4ca0b3faff4c18e47f63`/86014bytes/SHA
  `6034c893a115870c9eff7c837ce8e1da3fb1c12de94928b4a56b8191a1307699`.
  Cả hai giữ nguyên sau collect/mở lại. Không tạo WAV hoặc nhận xét nghe mới.
- Bản nền cuối có4channel (3nguồn âm+tempo automation),18mixer targets,9pattern,
  16bars/ramp như G4. Tải64pattern không đại diện cho project nhiều VST; chưa
  kiểm thử unplug phần cứng, driver khác, power loss hoặc network filesystem.
  fsync từng file không phải atomic transaction giữa nhiều file Piano.
- Raw reports/logs tại `.local/h1-live/`, harness `.local/h1-native.py`,
  `.local/h1-journal-crash.py`, `.local/h1-switch.py`. Các lần probe/harness lỗi
  ban đầu vẫn giữ: PID venv launcher khác PID thật, bootstrap thiếu pywintypes,
  pattern chưa chọn và mapping timeout; không được tính là ca đạt. Lần chạy đạt
  được liệt kê trong `.local/phase-h1-evidence.json` bởi `.local/h1-audit.py`.
- REA không dùng: public API, UI và fault probes đủ để mô tả các kết quả trên.

# H2 — Bộ cài và vận hành Windows / server0.14.0

## Hành vi và hồi quy

- **64 MCP tools**, thêm `fl_disconnect` local: nhả chính handles/lease, giữ process
  và unknown writes, không gửi MIDI/ghi DAW. Controller0.8.0/protocol1 giữ nguyên bytes.
- **474 passed, 1 skipped**; Windows symlink skip giữ giới hạn cũ. Ruff và parser
  PowerShell đạt. Tests mới bao phủ config merge/no-op/BOM rollback/modified backup,
  replace failure, installer ownership/idempotence, Piano handshake/pending uninstall,
  doctor offline/driver error và release tamper/runtime/path traversal.
- Installer kiểm tra Python x64/3.10–3.12, hỗ trợ roots/config/data explicit;
  không editable. Config merge giữ entry khác/env/options, backup trước atomic replace.
  Piano reinstall cùng mode giữ state/receipts/handshake; không reset về false.
- Log riêng từng PID để tránh nhiều process cùng rotate một file trên Windows;
 1MB +3 backups/PID, chưa tự dọn tổng logs. Doctor báo cả giới hạn cần UI, không
  suy mapping persistence hoặc clean exit từ một handshake.

## FL thật: quy trình đóng/mở có giám sát

Người dùng Save As project đang mở vào `.local/h2-live/manual-project/project.flp`
để giữ thay đổi riêng, rồi tự thực hiện FileExit và mở lại theo từng lượt. Không
ghi đè project nghiệm thu H1/G4. Lượt Requests output`---` tái lập việc quay về102,
hai output102 và handshake timeout sau restart; report lỗi được giữ.

Sau đổi Requests **output101**, Responses **output102**, Requests **input102**
Enable/FL MCP Phase A, Responses input Disable: cùng server **PID24572** đọc native
đạt, disconnect nhả ports/lease. Người dùng đóng hẳn FL; không còn process/cửa sổ,
MCP vẫn sống, đọc khi offline timeout. Mở lại cùng copy, không sửa MIDI: reconnect
available=true/API45. UI sau lượt này cho thấy output101/102 còn đúng. Disconnect
và lặp lại lượt đóng/mở thứ hai, không remap; reconnect tiếp tục đạt. Cuối lượt đọc
arrangement clean0/stopped/Record off/Song/position0/PPQ192, selection−1/−1, nhả cổng.

Đây là **hai restart thủ công** của quy trình explicit port/disconnect trên host
hiện tại; không chứng minh nguyên nhân FL gán lại `---`, nguyên nhân H1 partial
exit hoặc khả năng restart unattended. Không sửa registry/private API hoặc replay ghi.
Raw: `.local/h2-live/port101-persistent-session.json`, `midi-operator-evidence.json`.

## Cài mới, nâng cấp, rollback và gỡ

Windows PowerShell5.1 chạy bundle offline trên **venv/profile riêng**, tên thư mục
có khoảng trắng/tiếng Việt; config, data, Hardware và Piano roots đều tách khỏi
profile thật. Profile này không được nạp vào FL; native live ở phần trên dùng
controller thật đang cài. Không coi đây là một Windows OS/VM sạch.

| Ca | Kiểm chứng |
| --- | --- |
| Fresh offline | 44 wheels/hash, no-index/require-hashes, pip check; package0.14, 64tools stdio. Doctor local ok, cảnh báo Piano handshake chưa thử đúng thực tế. |
| Simulation | Stdio riêng có backend simulation explicit; không dùng thay bằng chứng FL thật. |
| Package rollback/nâng | Wheel0.13 dựng từ installed RECORD, xác minh33file; cài vào profile riêng rồi nâng0.13→0.14. Hash controller/manifest/Piano script/result/state và config giữ nguyên, custom env/options giữ. |
| Piano fixture | Cờ handshake đặt true trong metadata thử để phát hiện reset khi reinstall; đây là fixture, không tuyên bố đã chạy Piano read trong profile riêng. State thật cũ cũng giữ nguyên hash. |
| Config rollback CLI | Backup giữ BOM/CRLF, từ chối SHA current cũ sau can thiệp, khôi phục đúng bytes với SHA mới và backup thêm revision bị thay. |
| Gỡ profile | Gỡ riêng package/entry/owned bridge; giữ state, artifact/song markers, scripts khác, config khác, logs/backups/venv deps; pip check sau gỡ đạt. |

Gói offline dành **Python3.10/Windows x64**, 44wheels exact/hash và manifest inventory,
verifier từ chối runtime khác, hash/size đổi, path traversal và wheel không kê khai.
Không có chữ ký nhà phát hành; SHA/manifest không chống thay đồng thời cả hai.
Source installer nhận3.11/3.12 nhưng chưa live nghiệm thu. ZIP không bao gồm project,
config local hoặc FL/loopMIDI/Python installers. Build pin setuptools80.9.0/wheel0.45.1.

## Bảo toàn và đầu ra

- **274 file cũ giữ nguyên SHA256**: artifacts/songs/evidence cũ, config local/global,
  installed controller và toàn bộ Piano script/state đã thu trước H2. G1 full status
  vẫn completed/revision23, khớp biên bản G1. Không WAV hoặc nghe kiểm tra mới.
- Package thật tại venv ổ M được nâng0.14; MCP stdio64tools đọc FL thật/API45,
  reconnect/state/arrangement/Piano status đạt, disconnect cuối nhả ports/lease.
  Không cài lại hoặc thay bytes native controller/Piano của profile thật.
- Reports: `.local/h2-live/deployment-evidence-v2.json`, `config-rollback-evidence.json`,
  `final-installed-native.json`, `doctor-installed.json`; audit tổng hợp
  `.local/phase-h2-evidence.json`. Lượt harness đầu bị chạy hai tác vụ package trên
  cùng profile khi install chưa xong được loại khỏi ca đạt, giữ log để đối chiếu.
- H2 hoàn tất trong phạm vi trên. H3 tiếp theo: workflow RC đầu-cuối có sửa/restore,
  notes/pattern, bước UI arrangement/save/reopen/render, đo và nghe duyệt riêng;
  kiểm thử ma trận G4, chốt hợp đồng tools/changelog và tiêu chí1.0.

# H3 — Nghiệm thu RC và1.0.0 / 26/10/2026

## Kết quả và phạm vi

**1.0.0 cho workflow có giám sát trên host/target đã công bố.** RC1.0.0rc1 đã
nghiệm thu qua MCP stdio process riêng từ package cài trong venv ổ M; các tool
schemas/annotations giữ64tools, controller0.8.0/protocol1 không đổi. Bản final
được đối chiếu code với RC (chỉ version package khác), kiểm tra cài đặt và đọc
native riêng. Không suy kết quả thành hỗ trợ mọi Windows/VST/parameter/preset.

- **485passed/1skip**; test mới kiểm tra contract freeze, required gates, checksum
  evidence/WAV, chặn approval sai job/SHA/nguồn, critical issue và thiếu duyệt nghe.
  Skip vẫn là symlink Windows, không coi là đã kiểm thử redirected symlink tạo thật.
- `docs/contracts/mcp-tools-v1.json` chốt64schemas/annotations; SHA canonical
  `2373334bef2d6fb477116d190d72b07069e790841e6e57413ceb44d4fcce408e`.
  Candidate/native stdio và source contract đều khớp. Không thêm MIDI opcode.
- Candidate gate offline chỉ kiểm tra binding/trạng thái bằng chứng; không tự
  chứng minh UI/source identity/human listening và không tự promote/publish.

## Workflow FL thật trên copy riêng

| Bước | Kết quả |
| --- | --- |
| Working copy | Save As mới job `97b50ccb0cd849e88245637fa87f5164`; không ghi đè H2/manual project. |
| Control guard | Channel0pan0→0.125, read độc lập, request expected value cũ bị conflict, receipt restore và inventory khớp. |
| Pattern/steps | Đổi một bit cuối cửa sổ16step của pattern đang chọn, đọc độc lập/restore và toàn state cửa sổ khớp; không coi metadata là chứng minh clone contents. |
| Seek | Position0→768ticks→receipt restore0, đọc độc lập; không đổi automation bằng API chưa xác minh. |
| PPQ192/VST | Serum2/Main Vol0 và Supermassive/Mix0:0.5→0.375→0.5, từng lượt write/read/receipt restore độc lập. |
| Piano192 | Pattern13/G Outro/channel2/E Piano:16nốt→append một nốt muted→17; edit pitch60→61,time96→192,velocity0.25→0.5,pan0.5→0.75,mute→false. Restore edit rồi restore append, score trở về đúng16nốt nguyên bản. Mỗi mutation chạy UI confirm và read verify riêng. |
| Playlist UI | G Intro/bar1/4bars chuyển track1→3→1, quan sát hai lượt; Tempo vẫn track2, Main/Variation/Outro ở bars5/9/13. Không có machine clip inventory. |
| Save/reopen | Final copy job `16f4cf5f7ae04fb3b750d77c5defb639`,72126bytes/SHA `4f7e04bedfabcc2b1cc21826ad70261c255e7250e5804ec7b6b830be6b30c3f4`. Mở đúng path qua UI, score16nốt/PPQ192 đọc lại khớp nguyên bản. |
| Reconnect/journal | Nhả ports/lease, local diagnostics, reconnect available. Journal mới root riêng giữ revision/pending/hash qua process mới; recover observe giữ pending/no retry rồi abandon. Không sửa journal G1. |
| Stock/PPQ96 | Copy nguồn G1 ra `.local/h3-live/stock96-working.flp`, không save đè. 3x Osc parameter0 Osc1panning và Fruity Balance parameter1 Volume roundtrip/restore đạt; pan/steps/seek/reconnect đạt. Sau thử mở lại copy H3 final. |

Đường dẫn active/source vẫn dựa vào thao tác UI đã quan sát, không có API đọc
active FLP path. Native PPQ192/ticks12287/ms27616; stopped, Record off, Song,
position0 và selection−1/−1 trước chuẩn bị render. Sau lượt đọc Piano, chọn
pattern/editor có thể đổi dirty/selection metadata: mở lại copy đã collect, bỏ
riêng thay đổi UI thử nghiệm, không Save đè file đã collect.

## WAV và nghe duyệt

Render job **`cd307afc039147d19b09c53a0c83d0bc`** từ final copy trên, Full song /
Cut remainder / WAV24-bit integer / stereo44100Hz,16bars, UI total0:28. Kỳ vọng
duration27616ms do native trả **trước render**, không lấy số đo WAV làm expectation.

- WAV7.307.854bytes,1.217.945frames, **27.6178004535s**, duration delta1.800ms;
  cả6checks PCM đạt, không integer full-scale samples, silence trong giới hạn.
- SHA256 **`bfe7dc6ff7e69045adbf1b784c8c542673bdc8221799a91b7efd92f84e5e2edb`**.
- Integrated **−32.7LUFS**, true peak **−13.92dBTP**, LRA **4.6LU**; FFmpeg7.1,
  executable SHA `2ce797a0f88d7f067180338fb227f7b1928ea727bd9a4d7a1d022f7c52af71a3`.
  Chỉ đo input stats, không normalize/mastering hoặc chứng nhận EBU.
- Người dùng trả lời **"Nghe đạt yêu cầu H3"** cho đúng WAV này. Lời duyệt lưu
  riêng `listening-reply.json`, gắn job/SHA trong manifest. Trường listened=false
  của collector/analysis vẫn có nghĩa công cụ không tự nghe; lời duyệt ở receipt
  ngoài, không giả sửa report numeric thành lời nhận xét của máy.

## Cài đặt, bảo toàn và quyết định phát hành

- Profile riêng: cài offline0.14 từ H2 bundle, nâng1.0.0rc1 giữ nguyên bytes
  controller/manifest/Piano state/result/config;64tool contract khớp; gỡ RC giữ
  dữ liệu/tệp khác. Bản final1.0 có install/uninstall và package tests riêng.
  Profile tách biệt không tương đương một Windows VM sạch.
- **276 file cũ** trong manifest bảo vệ giữ SHA; **4 Piano runtime files** được
  archive sau tests rồi khôi phục pre-test bytes khi pending=null, giữ đủ32old
  snapshots/10old receipts/handshake. Evidence H3 giữ riêng, không import lại vào
  cache cũ. Tổng280file được đối chiếu; config global/local và controller không đổi.
- H3 audit tại `.local/phase-h3-evidence.json`, gate RC tại
  `.local/h3-live/acceptance-rc.json`; hồ sơ final riêng, ZIP/manifest/receipt trong
  `.local/releases/FLStudioMCP-1.0.0-win64-py310*`. Hash không phải chữ ký nhà phát hành.
- Giữ raw harness failures: so sánh nhầm extra fields `executed/piano_label_format`
  của begin với status đã sửa sang persistent fields; cleanup ban đầu dùng logical
  AppData bị chuyển hướng MSIX đã bị chặn trước write, sau đó dùng root canonical
  của PianoBridge. Đây là lỗi harness, không đánh dấu ca chưa hoàn tất là passed.
- Giới hạn1.0: workflow có giám sát, host hiện tại/Python3.10.11/FL26.1.7.5654/API45,
  target/plugin/PPQ/profile đã công bố. Clean VM/Python3.11/3.12 live, driver khác,
  unplug/power loss/network filesystem, unattended FL restart và mọi VST chưa được
  chứng nhận. REA không dùng; chưa có câu hỏi cần phân tích binary để khép H3.

# I1 — server1.0.1 / 26/10/2026

**516 tests đạt, 1 skip**, gồm31tests file bridge; ruff toàn bộ src/tests/scripts
đạt. Hợp đồng64tools và source controller MIDI0.8.0/protocol1 giữ nguyên. Test
không chứng minh các workflow chưa chạy trên FL thật.

I1 local research: controller file tách biệt, CLI/config/logs/installer/gỡ riêng;
strict bounded JSON, session/deadline/owner/duplicate guards, durable write marker
và explicit read-only review sau unknown. Mặc định tắt ghi, opt-in chỉ pan/restore.
Không thay server MIDI bằng file hoặc mở thêm private API.

FL26.1.7.5654/API45/Python nhúng3.12.1, externalPython3.10.11x64. CopyI1 từ H3,
4channel/9pattern/PPQ192/tempo ramp. Embedded Unicode bytes I/O/fsync đạt;
str binary path/replace/remove báo SystemError. Có input Enable và một assignment
output khớp thì đọc được; cả hai outputs`---` khiến OnInit có/ticks0/stale. Không
kết luận file loại bỏ MIDI setup hoặc driver. Root cause activation chưa xác định.

Pan E Kick0→0.125→0 có đọc độc lập/receipt restore. Lost reply và client crash
sau publish thật đều giữ pending qua client restart, chặn ghi mới; operator
review bằng reads rồi restore riêng, không tự replay. Cùng MCP PID420 sống qua
FL File→Exit/restart, session cũ bị chặn/reconnect reads đạt; sau mở lại copy40
reads đạt. Mapping101/102 giữ ở lượt đó, không phải nghiệm thu mọi restart.

Đối chứng40sample/nhóm: MIDI p50 khoảng11ms idle/playback; file idle61ms trước
restart/109ms sau restart, playback73ms. File save-changes modal20sample đạt,
MIDI modal chưa đo. Lượt read-only cuối10sample đạt sau tắt host write gate;
FL trả về Phase A/101–102. Chi tiết, raw reports/fault labels:
[FILE_BRIDGE.md](FILE_BRIDGE.md). Quyết định giữ MIDI mặc định.

Raw local `.local/i1-live/`, tổng hợp SHA/protection/package receipts tại
`.local/phase-i1-evidence.json`. Bản build offline1.0.1 nằm riêng trong
`.local/releases/FLStudioMCP-1.0.1-win64-py310*`; bundle không thu project/log riêng.
Giữ `pytest-first.log` có hai lỗi race WinError32 ban đầu, sửa fixed mailbox
publish-once rồi chạy lại suite đầy đủ. CI matrix3.10/3.11/3.12 đã cấu hình;
chưa chạy remote, Windows sạch/máy thứ hai và Python3.11/3.12 live. Không dùng
bằng chứng H3 nghe duyệt để tuyên bố đã render/nghe một bản audio I1 mới.

# I3 — server1.1.0 / 13/11/2026

**543tests đạt/1skip**, gồm27tests desktop; ruff đạt. Default64tool contract
giữ nguyên; opt-in UI thêm5tools. MCP stdio69tools thật với CLI serve flags,
native capabilities/API45, state, Piano status và desktop observe/status đạt;
nhả ports sau kiểm thử. Controller0.8.0/protocol1 không đổi.

Host Windows11 x64, Python3.12.16, FL26.1.7.5654/API45; agent-desktop1.2.0/JSON2.6
pin native executable SHA. Giữ source/venv/data trước thay đổi; code và OpenSpec
lưu riêng. Python3.10 base cũ mất nên tạo lại venv tại cùng path bằng3.12.16.
Piano manifest pin AppData Codex package; sửa một env field config về đúng state
root sau xác minh SHA/pending=null, có backup. Giữ32snapshots/10receipts/handshake.

| Probe | Kết quả thực tế |
|---|---|
| Main/menu FL | Main full tree0interactive refs; menu surface refused. Không tự dựng API UI |
| Native Save As FLP | Stage semantic SetValue/read-back, submit once, dialog gone và collect file đạt |
| Preset Save As FST | Ctrl+Shift+S từ Mixer mở FST; parser chặn trước action cho job FLP |
| Open | Layout1148/1136 khác modern Save As; sau probe source thật hỗ trợ legacy layout. Stage/Open copy đã collect đạt, SHA giữ |
| WAV filename | Stage/submit render job path, phase handoff_required; không Start qua backend |
| Render settings/effect selector | Snapshot chính từng dialog complete,0interactive refs; giữ visual operation |
| Render sau handoff | Agent computer use đối chiếu Full song/Cut/24-bit/stereo, Start qua UI; collect44100Hz27.617800s,6PCMchecks đạt |
| MCP crash | Real stdio child exit42 sau filename set/trước submit; marker stage_pending giữ, process mới chặn submit, output absent; review rồi Cancel |

Copy job `3d51f9a187ff461fae7c8d620f48984d`,72085bytes,
SHA `bc0f60b5be7ceaed9b4e75406a93d2ea040fce3f96c9a4427569aae97efa5ffb`.
Render job `6c2d03083af7443e890502153013f3d5`,7307854bytes,
SHA `f232a0167d394750ea3005b323421f5d11bf30f26a382ea2bd4df9a64fcf95e5`.
Duration expectation27.616s trước render, delta1.800ms; chưa có listening attestation
I3. Không chuyển lời nghe duyệt H3 sang output này hoặc tuyên bố mọi content đúng.

Unit tests riêng: unknown/submit crash, output exists, changed process/window/job/
filename, expired intent, partial/ambiguous dialog, binary hash, timeout/output
budget và disk-intent failure. Không gộp chúng thành live fault evidence.

Giữ các lượt lỗi ban đầu: inherited ACL do adapter home được precreate, sửa để
CLI tự quản lý private state; Open layout khác Save As bị chặn trước action rồi
mới bổ sung theo snapshot. Unknown không retry hoặc tự fallback physical input.
Raw `.local/i3-live`, evidence tổng hợp `.local/phase-i3-evidence.json`.
Hướng dẫn/cấu hình: [DESKTOP_BACKEND.md](DESKTOP_BACKEND.md).

Bundle1.1.0 cho Windows x64/Python3.12, package/profile cài/gỡ riêng, hash verifier;
không gồm binary agent-desktop hoặc dữ liệu desktop. Nghiệm thu máy thứ hai/Windows
sạch chờ theo người dùng; chưa chạy lại mọi workflow H3/Piano trên Python3.12.

# I4 — server 1.2.0 / 17-11-2026

550 tests đạt, 1 bỏ qua. Ruff đạt. Kiểm tra inventory và schema 64/69/72 trên
ba chế độ cấu hình. Nghiệm thu qua MCP stdio với FL 26.1.7.5654/API 45.

| Kiểm tra | Kết quả |
|---|---|
| Save As và mở lại | Bản sao 72.142 bytes. SHA sau reopen `42fcdd58d3a2facf1aaa9eb0786ed98477c688203bed330c12644c8019b59e7f` |
| Crash và phục hồi | Exit 42 sau I3 xác minh Save As. I4 lưu `pending`. Process mới kiểm file và metadata trước khi sang Open, không lặp submit |
| Handoff render | Đối chiếu trực quan Full song, Cut, 16 bars, WAV 24-bit integer stereo trước khi bấm Start trong FL |
| WAV | 44.100 Hz, 2 kênh, 27,617800 giây so với kỳ vọng 27,616. Sáu kiểm tra PCM đạt |

Run `a255fe618f4c4dd38af18c2993aa8d10`, revision 15. SHA WAV
`4574bb9d21f2ad89967871dd509575085419ee2c6cc961ef281b5f11e8eac4ce`.
Chưa có lượt nghe duyệt output I4. Crash sau dispatch khi kết quả còn mơ hồ
được kiểm thử ở mức unit. Máy thứ hai/Windows sạch vẫn chờ theo I2.
Evidence local tại `.local/phase-i4-evidence.json`. [Quy trình I4](DELIVERY_WORKFLOW.md)
