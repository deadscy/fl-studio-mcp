# Khảo sát Giai đoạn A — 22/10/2026

## Kết luận kiến trúc

Chọn SDK MCP Python chính thức, stdio và MIDI Scripting công khai. Hai cáp MIDI
tách chiều yêu cầu/phản hồi; không có socket lắng nghe, file lệnh hoặc hàm gọi API tùy ý.
Code viết mới, không sao chép controller của các repo khảo sát.

## REA và các lựa chọn

| Nguồn đã đọc | Bằng chứng | Quyết định cho A |
|---|---|---|
| [morluto/rea](https://github.com/morluto/rea) | README, package.json; package `rea-agents` 6.7.0, MIT; commit khảo sát `e93e3b1e7d6e7e4f49c2de24b92452ec29e853f8` | Công cụ phân tích ứng dụng/binary và runtime. Không cung cấp API điều khiển FL. Không cần cài để triển khai A. |
| [karl-andres/fl-studio-mcp](https://github.com/karl-andres/fl-studio-mcp) | README, pyproject; FastMCP, mido, python-rtmidi, pynput; MIDI và Piano Roll scripts | Tham khảo cách chia lớp. Phần kích hoạt script qua bàn phím nằm ngoài A. |
| [alansork/fl-studio-mcp](https://github.com/alansork/fl-studio-mcp) | pyproject, cấu trúc src; SDK mcp, mido, python-rtmidi, filelock; README mô tả MIDI + file IPC | Phương án gần nhu cầu; A chọn thông điệp SysEx nhỏ, bỏ hàng đợi file. |
| [Zierax/fl-studio-mcp](https://github.com/Zierax/fl-studio-mcp) | Cấu trúc repo, `fl_controller/device_FLStudioMCP.py`, blob `79e7de811588f2f710903a62fa0bff29055ba4f6` | Phạm vi rộng, controller có thực thi động. Không đưa cơ chế đó vào A. |

Khảo sát là đọc nguồn công khai, không phải chứng nhận các repo chạy được trên máy này.
Không cài các server cộng đồng hay REA. Không phân tích binary, tiêm mã, đọc bộ nhớ,
thay DLL, sửa FLP hoặc đụng cơ chế bản quyền FL Studio.

## Hợp đồng API có nguồn

[Image-Line MIDI Scripting reference](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/midi_scripting.htm)
là nguồn chính cho bảng sau. Số API là phiên bản scripting, không phải năm phát hành FL.

| Mục | API được tài liệu hóa | Tối thiểu |
|---|---|---|
| Nhận/gửi | `OnSysEx(event)`, `event.sysex`, `device.midiOutSysex(message)` | 1 |
| Phiên bản | `general.getVersion()` | 1 |
| Trạng thái | `transport.isPlaying()`, `isRecording()`, `getLoopMode()`, `getSongPos()` | 1 |
| Transport | `transport.start()`, `transport.stop()` | 1 |
| Tempo đọc | `mixer.getCurrentTempo(asInt=0)` | 1 |
| Tempo ghi | `mixer.setCurrentTempo(tempo, asInt=0)` | 38 |
| Điều kiện ghi | `general.safeToEdit()` | 29 |

Capability kiểm tra callable ở runtime; tempo cần cả API >=38. Không suy ra capability
từ nhãn “FL Studio 2026”. Không có fallback bằng phím tắt hoặc tên hàm phỏng đoán.

Manual mô tả `midiOutSysex` với kiểu “string”; [API stubs của IL-Group](https://il-group.github.io/FL-Studio-API-Stubs/midi_controller_scripting/device/device/)
ghi `bytes` và yêu cầu đủ F0/F7. Bản A gửi bytes có đủ khung. Đây vẫn là điểm phải
kiểm chứng trong FL. Stubs bổ trợ, không thay thế manual hoặc kiểm thử runtime.

[Tài liệu toolbar](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/toolbar_panels.htm)
nêu 10–522 BPM. Kiểm thử thực ngày 22/10/2026 trên FL 26.1.7/API 45 cho thấy
`getCurrentTempo()` và `(0)` trả 140000 khi UI là 140 BPM, còn `(1)` trả 140.0.
`setCurrentTempo(140.0, 1)` và thử 140.125 BPM cũng đã xác nhận đúng trên UI/đọc lại.
Bản 0.1.1 trở đi dùng tham số thứ hai `1` rõ ràng cho cả đọc và ghi; không đoán
đơn vị từ tên `asInt` trong manual. Có regression test và kiểm tra BPM bất thường.

## API đọc của Giai đoạn B

Danh sách channel dùng `channelCount(1)` và các getter `useGlobalIndex=True`
(volume dùng `(index, 0, True)`), yêu cầu API >=33. Danh sách mixer dùng
`getTrackCount()` (API >=38) để đếm insert, cộng Master ở index 0. Không dùng
`trackCount()` làm cận index: trên host này nó còn tính utility track và truy cập
index utility liên tiếp đã gây cảnh báo `Invalid mixer track nr 17`.
Số insert là động, phù hợp nút **+** của FL Studio 2026.

Pattern dùng `patternMax()`, `isPatternDefault(index)`, `patternNumber()` và
`getPatternName(index)`; yêu cầu API >=23. Runtime phát hiện `patternCount()=3`
cho các slot 1/3/7, còn `patternMax()=999` là sức chứa trên host này. Không thể
dùng 1..count làm danh sách index. Bản 0.2.1 quét tới maximum do host trả về và
bỏ các slot mặc định trống; slot đã đổi tên/màu được giữ kể cả chưa có nốt.
Project trống có bank 0 nhưng current slot vẫn là 1; metadata trả riêng slot hiện tại.

Fixture được tạo qua UI (Save As, Clone channel, Group selected, mixer **+**) và
API scripting công khai trong Script output, không sửa cấu trúc FLP bằng code ngoài.
Đã đọc lại step ở từng pattern để xác nhận có dữ liệu. Không thêm chức năng
thực thi Python tùy ý vào MCP. Tham khảo UI chính thức:
[Channel Rack](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/channelrack.htm),
[Mixer](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/mixer.htm).

Trang mixer 16 dòng ban đầu gây timeout trong đường MIDI hiện tại. Giới hạn trang
1024 bytes và `next_start` đã truyền thành công toàn bộ 17 mục mixer trong 3 trang.
Đây là ngưỡng vận hành đã kiểm thử, không phải kết luận về giới hạn mọi MIDI driver.

## API ghi C1 — bản 0.3.0

Nguồn vẫn là [MIDI Scripting reference](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/midi_scripting.htm).
Các setter `channels.setChannelVolume/setChannelPan/muteChannel` truyền global=True
(API >=33); mixer `setTrackVolume/setTrackPan/muteTrack` dùng index Master/insert
và count động (gate >=38). Các getter tương ứng đối chiếu trước và sau ghi. Mute
truyền 0/1 rõ ràng tới API, tool chỉ nhận boolean; không dùng toggle mặc định -1.

Host API 45 cập nhật mute mixer trễ sau callback. Đã sửa từ read-back tức thì sang
xác nhận OnIdle (event chính thức từ API 1) có giới hạn 750 ms/deadline, chỉ đọc lại,
không gửi lại setter và không sleep trong FL. Callback OnProjectLoad (API 16)
xóa receipt khi bắt đầu load. Runtime đã qua cả sáu setter và restore có guard.

`general.saveUndo`, `general.undo` và flag 32 được tài liệu hóa nhưng probe này chưa
khôi phục volume; hằng `midi.UF_KNOB` không được export trên host. Không bật native
undo theo tên hàm đơn thuần. Dùng receipt chỉ khôi phục một thuộc tính đã xác minh;
chi tiết probe và giới hạn trong [EDITING.md](EDITING.md).

## MCP và Windows

[SDK Python chính thức](https://github.com/modelcontextprotocol/python-sdk) hiện có cả dòng 2.x.
Bản A pin **mcp 1.30.0**, đã cài và kiểm thử interface `mcp.server.fastmcp.FastMCP`
trong môi trường này; không ghép ví dụ 2.x với dependency 1.x.

[Mido/RtMidi](https://mido.readthedocs.io/en/stable/backends/rtmidi.html) không tự tạo
virtual port trên Windows. [loopMIDI](https://www.tobias-erichsen.de/software/loopmidi.html)
cung cấp cáp; cổng chỉ tồn tại khi ứng dụng đang chạy.

Đã kiểm tra metadata PyPI: `python-rtmidi` 1.5.8 có wheel Windows x64 cho CPython
3.10–3.12, không có 3.14. Dùng Python 3.10.11 đã cài, tạo venv riêng.
`requirements.lock` pin cả dependency bắc cầu và công cụ kiểm thử của môi trường Windows này.

## Ranh giới xác minh

Tài liệu xác nhận tên/chữ ký API. Unit tests kiểm tra code dựa trên hợp đồng đó.
MCP stdio tests kiểm tra giao thức thật với DAW mô phỏng được đánh dấu rõ.
Kiểm tra MIDI driver không xác minh callback FL. Handshake và smoke test đã thực
hiện với FL chạy thật trên API 45; phạm vi và phần chưa thử nằm trong `VALIDATION.md`.
# C2 runtime verification — 2026-10-23

The official [Piano Roll scripting API](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/pianoroll_scripting_api.htm)
and [Piano Roll menu](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/pianoroll_menu.htm)
were compared with the installed `System/Config/Piano roll scripts/Piano roll script reference.txt`.
On FL 26.1.7.5654/API 45, a read-only probe established separate Python runtimes:
MIDI cannot import `flpianoroll`; Piano Roll cannot import `channels`, `patterns`,
`transport` or `general`. Piano Roll score reports PPQ 96, 4/4 on the test fixture.
An attempted probe file write failed with `_io.FileIO` SystemError. No supported
automatic launch/return channel was established, so C2 deliberately exposes an
assisted UI workflow and never treats generated script output as executed DAW work.

Documented Note/getNote/addNote/deleteNote/ScriptDialog/Utils.ShowMessage were then
used successfully on a separate project copy. Independent reads exposed filter
quantization after script completion (0.5 → 128/255); code normalizes fcut/fres
to their observed 8-bit representation and tests cover the transition.
Additional independent reads verified velocity .8 → 102/128 and pan .37 → 47/128;
these fields are normalized to committed 1/128 steps before preparing writes.
No binary analysis or private interface is used; the existing CodexAgent script
was not modified or invoked for C2.
Full scope/limits: [PIANO_ROLL.md](PIANO_ROLL.md).

## C3 — kiểm tra lại file I/O và chỉnh nốt (23/10/2026)

Probe C2 ghi ra đường dẫn ngoài thư mục script thất bại; không đủ cơ sở kết luận
mọi file I/O bị cấm. Probe C3 dùng tệp JSON đã tạo sẵn trong **Settings/Piano roll
scripts**: đọc challenge, ghi proof và PPQ 96 thành công trên host hiện tại. Không
đổi security setting hoặc vượt lỗi bằng private API. C3 chỉ dùng một result file
riêng trong thư mục đó và buộc live read/collect handshake trước khi ghi nốt.
Không khẳng định phạm vi filesystem được cho phép trên host khác từ một probe.

Đã chạy Note property setters, getNote/deleteNote/addNote qua API trên 64 nốt,
bao gồm bản trùng, thay pitch/time làm đổi thứ tự và xoá/khôi phục. Lượt read độc
lập sau commit được bắt buộc trước receipt. Utils.log ghi marker kết quả, server
đọc JSON trực tiếp, không cần chép từ dialog trong file mode. Runtime vẫn không
có transport/target ID/trigger đã xác minh; UI chạy và kiểm tra đích được giữ rõ.
Không dùng repo cộng đồng làm bằng chứng tương thích runtime. Source, các giới hạn
và tiêu chí nghiệm thu: [PIANO_ROLL.md](PIANO_ROLL.md), [VALIDATION.md](VALIDATION.md).

# Bổ sung D — 2026-10-23

Đối chiếu [public MIDI scripting manual của Image-Line](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/midi_scripting.htm)
và chạy probe trên FL 26.1.7.5654/API45; không dùng private API hoặc dịch ngược.
Các nhóm native đã thực thi: channel/mixer/pattern name/color, explicit solo,
channel target FX, grid bits, pattern select/name/clone, send active/level/routing,
event editor và window visibility/focus. `clonePattern(index,destIndex)` dùng
destination công khai từ API43; không bật destructive clearPattern để làm undo.

Sai khác host cần xử lý: native màu có dấu ARGB, thành phần 0 quan sát bị đổi thành
20; getter send level trên route inactive ném RuntimeError; openEventEditor có thể
đóng Piano Roll đang mở; caption ngay trong callback chưa phản ánh title channel
mới. D giới hạn palette, biểu diễn inactive level null, ép show/focus editor và giữ
kiểm tra target qua UI. Native pattern length được giữ raw, không giả định đơn vị.
Các kết quả đều giới hạn host này; [WORKFLOW.md](WORKFLOW.md) ghi policy cụ thể.

# Bổ sung E — 2026-10-23

Đối chiếu lại [public MIDI API của Image-Line](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/midi_scripting.htm):
`plugins.isValid/getPluginName/getParamCount/getParamName/getParamValue/setParamValue`
với global channel indices; optional `getParamValueString`; mixer `getTrackPluginId`,
`focusEditor`, `getTrackPeaks`; channel `showEditor/focusEditor`. E gate API>=38,
dù một số hàm có từ bản thấp hơn. FX slot0..9 đối chiếu
[Mixer manual](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/mixer.htm).

Live host26.1.7.5654/API45: 3x Osc114 parameter; Fruity Balance2; read/write/restore
parameter0 của cả hai và effect Volume1; editor mở đúng qua API và kiểm tra UI.
Sampler có sample vẫn `isValid=false`, không suy ra empty/audio silent từ kết quả.
Chuỗi formatted value có hỗ trợ trong hai plugin thử; public API ghi rõ có thể
không hỗ trợ ở plugin khác. Chuỗi thiếu trả null, không đoán đơn vị hay writable map.

Không xác minh được API public nạp plugin/preset theo arbitrary path. Dùng picker
và Browser FL để nạp 3x Osc/Bassline, Fruity Balance, kick/piano stock vào project
copy; đọc lại metadata/values và đo peak. Peak có smoothing/decay sau gain0: test
DSP dùng phần cuối chuỗi lấy mẫu, không đòi mẫu đầu bằng0. Peak không phải PCM,
không chứng minh thiết bị output có tiếng. Giữ `load_plugin/load_preset=false`,
`stable_instance_identity=false`, `native_undo=false`; không dùng REA/private API.

Mở lại demo đã lưu với preset Bassline phát hiện parameter41 và58 (`Use envelope`)
trả **-1**, formatted `-100%`. Không suy diễn thành boolean hoặc clamp về0. E giữ
raw value, normalized value null và writable=false; read/list tiếp các parameter
còn lại. Setter từ chối trước ghi, live thử parameter41 và đọc lại không đổi.
Có regression tests cho cả giá trị âm và >1. Đây là sai khác host/preset đã quan
sát, không phải mở rộng hợp đồng setter ngoài0..1.

# Bổ sung F — 2026-10-23

Đối chiếu [MIDI scripting reference](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/midi_scripting.htm):
Playlist getters tên/màu/mute/solo; transport mode/position/length; general project
title/changed flag/PPQ/ticks-per-bar; arrangement selection. F gate API>=38 và
callable thực, dùng SONGLENGTH_ABSTICKS=2, SONGLENGTH_MS=0 được kiểm tra runtime.
`setLoopMode()` là toggle, nên tool explicit mode chỉ gọi nếu khác và đọc lại.
Không xác minh được public clip CRUD/count, save/export theo arbitrary path hay
active project path; các capability tương ứng false. Không suy ra title là path.

Host API45 đã đọc metadata track1 và128; track0 gây RuntimeError. Pilot chỉ quét
1..128, total=null; đây không phải khẳng định số Playlist track tối đa của FL.
Song9bars ở140BPM, PPQ96/ticks-per-bar384 trả3455ticks,15424ms; WAV Full song dài
15.428571s. Giữ raw getter; duration collector cho sai khác tối đa50ms. Selection
không có vùng là -1/-1 trên fixture. Mode và seek96ticks đã apply/read/restore.

[File menu](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/menu_file.htm)
và [Export manual](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/fformats_save_export.htm)
làm căn cứ thao tác UI Save As, Open và WAV export. Đã kiểm tra dropdown clip
nguồn riêng với current pattern, đặt9clips, Save As đường dẫn mới, mở lại, xuất
Full song/Cut remainder/16-bit/stereo; Audio Settings đọc44100Hz. Không nạp REA,
private API, sửa binary FLP hoặc tự động hóa hotkey không quan sát UI. Chi tiết
job/PCM verification/identity còn giới hạn: [ARRANGEMENT.md](ARRANGEMENT.md).

# G1 — server0.9.0 / 2026-10-23

G1 không bổ sung interface FL hoặc dependency mới: reuse các phép đọc/ghi A–F
đã xác minh, controller giữ0.8.0/protocol1. Plan/journal chạy ngoài FL, fixed
transitions và allowlisted reads; không có Python/API/tool dispatch tùy ý hoặc
trigger UI. Snapshot label ràng buộc attempt không giải quyết machine target ID.
Live phát hiện write64steps vượt conservative reply budget trước apply; demo
dùng windows16 với token/read-back riêng. Native song16bars trả6143ticks/31995ms,
WAV32s phù hợp ngưỡng F. Không suy ra LUFS/true peak từ RMS/sample peak. Phạm vi
đã chạy và phần nghe còn chờ: [VALIDATION.md](VALIDATION.md).

# G2 — server0.10.0 / 2026-10-23

Các nguồn mới đã đối chiếu trước triển khai:

- [FFmpeg loudnorm](https://ffmpeg.org/ffmpeg-filters.html#loudnorm): đo input,
  dynamic true-peak detection192kHz, print_format và policy dual_mono.
  Binary thực tế7.1 đã probe/filter chạy thật, không suy capability từ tên package.
- [ImageIO FFmpeg](https://github.com/imageio/imageio-ffmpeg) và
  [PyPI0.6.0](https://pypi.org/project/imageio-ffmpeg/0.6.0/): executable đi kèm
  platform wheel, public get_ffmpeg_exe; pin wrapper và ghi hash/version engine.
- [FL Export](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/fformats_save_export.htm):
  tail controls qua UI. Cut/Leave đã export trên cùng bản sao; không tự quy đổi
  selection raw hoặc công bố wrap chưa thử.

G2 không dùng REA/reverse engineering, private API hay sửa binary FLP. Phép đo
không thay audio, source hoặc review G1. Tín hiệu tổng hợp chỉ sanity checks,
không thay bộ conformance EBU. Chi tiết số đo/nguồn file: [VALIDATION.md](VALIDATION.md).

# G3 — server0.11.0 / 2026-10-24

Đối chiếu lại manual chính thức
[MIDI arrangement](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/midi_scripting.htm),
[Playlist](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/playlist.htm)
và [Export](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/fformats_save_export.htm).
selectionStart/End có sẵn nhưng manual không chỉ rõ đơn vị. UI16bars/PPQ96 cho
raw0..6144; vùng5–9 cho1536..3072, được lưu và mở lại. Không suy từ hai phép thử
này sang PPQ/host khác hoặc seconds khi có tempo automation. Selection tool dùng
operator duration, raw context và token; đối chiếu Song selection/Total time ở UI.

Wrap đã chọn trực tiếp trong export. Manual mô tả giới hạn tail ở bar cuối;
numeric duration không chứng minh loop nghe đạt. PCM24-bit integer đã export và
collect thật; dropdown FL32-bit là float, không dùng nó cho collector integerPCM32.
Không reverse engineer FLP, nạp REA hoặc dùng API selection setter chưa xác minh.

Probe tương thích giữ metadata/raw observations. 3x Osc114params gồm hai raw−1,
Fruity Balance2params, Sampler inaccessible và effect slot trống là kết quả khác
nhau. Không suy “MIDI plugin API không đọc được” thành “instrument không phát âm”.
Giới hạn và evidence: [RENDER_PROFILES.md](RENDER_PROFILES.md), [VALIDATION.md](VALIDATION.md).

# Kế hoạch REA bổ trợ / 2026-10-24

Đọc lại [README chính thức REA](https://github.com/morluto/rea) ngày24/10/2026:
REA là MCP/CLI phân tích, có native binary qua provider và các hướng JavaScript/
Electron/.NET; không phải API điều khiển FL Studio. Native analysis cần engine
phù hợp, host support phụ thuộc provider; README vẫn gọi hướng Windows Ghidra
là experimental. Chưa xác minh REA/provider chạy trên máy này, chưa cài hoặc
chạy REA cho dự án. Tài liệu nhánh main là khảo sát, không phải version đã pin.

Nhánh R tùy chọn bắt đầu trong G4 nếu có vấn đề tương thích cụ thể chưa giải
quyết bằng docs/API/probe thông thường. Thử trước trên fixture có quyền phân
tích, kiểm tra Windows/provider, rồi ghi bằng chứng + hạn chế + test tái lập.
Phân tích FL hoặc plugin thương mại chỉ sau khi xác minh phạm vi được phép;
giữ yêu cầu ban đầu không reverse engineer trái điều khoản. REA không cấp quyền
đối với phần mềm đích. Không biến phát hiện nội bộ thành public API đã xác minh.

REA có thể dùng lại để điều tra lỗi H1 phù hợp, không là dependency runtime hay
điều kiện bắt buộc phát hành1.0. Chi tiết tiêu chí: [ROADMAP.md](ROADMAP.md).

# G4 — server0.12.0 / 2026-10-24

Đối chiếu lại public
[MIDI scripting](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/midi_scripting.htm)
cho getParamCount/getParamName/getParamValue/setParamValue/getSongLength/getRecPPQ,
[Project settings](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/songsettings_settings.htm)
cho PPQ và
[Export](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/fformats_save_export.htm)
cho scope/length/total time/Cut. Dùng các tools đã có, không thêm automation CRUD
hoặc suy getParamCount thành bank toàn bộ control ghi được.

Native trả4240indices cho Serum2.1.5/Supermassive5.0.0 VST3; probe chỉ đọc các
khoảng bounded, phần cuối có MIDI Channel Aftertouch. Một parameter/plugin đã
ghi/read-back/receipt restore thật. PPQ192 và tempo ramp đặt bằng UI đã save/
reopen/render; duration native whole-song khớp WAV trong dung sai trên fixture.
Selection vẫn operator expectation, không thêm API đọc tempo map hoặc công thức
chuyển raw tổng quát. UI chỉ hiện giây nguyên, không cung cấp độ chính xác50ms.
Không dùng REA/private API, không sửa FLP binary; chi tiết [COMPATIBILITY.md](COMPATIBILITY.md).

# I1 — Nghiên cứu cầu nối qua file / 2026-10-26

Người dùng đã xác nhận đưa thử nghiệm file IPC vào bản tiếp theo sau1.0.0.
I1/1.0.1 đã triển khai prototype riêng và probe trên FL2026; giữ MIDI mặc định.
Báo cáo và hạn chế: [FILE_BRIDGE.md](FILE_BRIDGE.md).

Nguồn đã đối chiếu trong lượt đánh giá cộng đồng ngày26/10/2026:

- [Goldwep README](https://github.com/Goldwep/FLStudio-MCP-Goldwep): công bố
  v1.0.1 dùng file IPC và live verification trên FL2024 v24.2.2. Piano scripts
  vẫn là một bề mặt riêng; file IPC không tự mở thêm public API Playlist/render.
- [FileBridge implementation](https://github.com/Goldwep/FLStudio-MCP-Goldwep/blob/main/src/bridge/file_ipc.ts):
  JSON request/response, request ID, heartbeat, timeout và polling file chưa ghi
  xong là các hướng thiết kế để tham khảo. Không coi mã đã đọc là kết quả chạy
  thật trên host FL2026 của dự án, hoặc sao chép mà chưa kiểm tra license/revision.
- [Báo cáo probe](https://github.com/Goldwep/FLStudio-MCP-Goldwep/blob/main/docs/PROBE-REPORT.md):
  có các hạn chế embedded Python và cập nhật thay đổi transport. Phải đọc trạng
  thái cập nhật cuối, không lấy đề xuất socket cũ làm kiến trúc đã nghiệm thu.
- [MIDI scripting chính thức](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/midi_scripting.htm):
  OnIdle là callback được công bố, nhưng hành vi nạp controller, cadence, I/O và
  phụ thuộc MIDI của prototype phải được probe trên FL/API thực tế.

Câu hỏi chính: file IPC có giảm số bước cấu hình và lỗi đóng/mở FL trên máy này
hay chỉ chuyển rắc rối sang filesystem/controller activation? Phải đo riêng nhu
cầu loopMIDI/input enable, phục hồi, stale/partial/duplicate files, latency và
nguy cơ thực hiện lặp mutation. Không tự suy session ID thành định danh ổn định
của project; giới hạn active project path/identity của1.0 vẫn còn.

Revision đọc trước prototype:
[`68cd3996fe1c0d9fa3e4ffc5ca105315d147e07f`](https://github.com/Goldwep/FLStudio-MCP-Goldwep/tree/68cd3996fe1c0d9fa3e4ffc5ca105315d147e07f),
commit2026-07-21T09:46:42Z. [License tại revision](https://github.com/Goldwep/FLStudio-MCP-Goldwep/blob/68cd3996fe1c0d9fa3e4ffc5ca105315d147e07f/LICENSE):
MIT ©2026Goldwep. Đã đọc file_ipc.ts, phần bridge file I/O và cập nhật probe report;
prototype của dự án viết độc lập, tái dùng Controller hiện có, không copy source.
Không dùng số110tools trong README Goldwep làm bằng chứng tương thích trên FL2026.

Probe thực tế: bytes path binary I/O/fsync đạt; str path binary và replace/remove
báo SystemError. Một enabled input và output assignment khớp vẫn cần trên lượt
thử hiện tại; bỏ cả hai outputs khiến OnInit có nhưng OnIdle ticks0. File client
không mở/gửi MIDI, nhưng điều đó chưa chứng minh bỏ được loopMIDI/controller setup.
Đọc file khoảng61–109ms p50, MIDI khoảng11ms trong các lượt so sánh. Pan/restore,
unknown marker qua lost-reply/client crash và MCP sống qua FL restart đạt trên
copy thử; không suy sang mọi host/driver hoặc full backend parity.

Gate, kết quả go/no-go và các nghiệm thu còn lại: [ROADMAP.md](ROADMAP.md).
MIDI giữ mặc định; không fallback replay mutation. Không cần REA cho nghiên cứu này.
