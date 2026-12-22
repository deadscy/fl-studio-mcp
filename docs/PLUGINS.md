# E — Plugin và tín hiệu âm thanh (0.7.0)

Sáu tools mới dùng public MIDI Controller Scripting của Image-Line; tổng cộng
43 tools MCP. Đã chạy thật trên FL Studio 26.1.7.5654 / API45 với **3x Osc**
(114 parameter) và **Fruity Balance** (2 parameter). Đây là pilot trên hai plugin
cụ thể, chưa phải ma trận tương thích mọi VST/plugin/preset.

Đây là phạm vi E lúc phát hành. Server hiện tại0.12.0 có61tools; các tools E đã
chạy hồi quy với controller0.8.0 trong G1. Save As/WAV có bước UI và kiểm tra PCM được mô tả
riêng trong [ARRANGEMENT.md](ARRANGEMENT.md).

G4 đã thử thêm Serum2.1.5 và ValhallaSupermassive5.0 VST3, một parameter ghi/
restore cho mỗi plugin, save/reopen và render ở PPQ192. Phạm vi theo phiên bản,
parameter và preset cụ thể: [COMPATIBILITY.md](COMPATIBILITY.md).

## Tools và index

| Tool | Dữ liệu/guard |
|---|---|
| `fl_read_plugin(scope,index,slot=-1)` | Metadata, `valid` và token |
| `fl_list_plugin_parameters(scope,index,expected_token,slot=-1,start=0,limit=8)` | Trang parameter; token từ `fl_read_plugin` |
| `fl_read_plugin_parameter(scope,index,parameter,slot=-1)` | Một value, tên và token để ghi |
| `fl_set_plugin_parameter(scope,index,parameter,value,expected_token,slot=-1)` | Value chuẩn hóa 0..1, read-back OnIdle, receipt |
| `fl_open_plugin(scope,index,expected_token,slot=-1)` | Yêu cầu mở editor; token metadata, phải đối chiếu UI |
| `fl_read_audio_levels(index=0)` | Snapshot peak L/R của Master hoặc insert |

`scope="channel"`: global channel index từ 0, `slot=-1`. `scope="mixer"`:
Master index0 hoặc insert đang có, **slot0..9 tương ứng UI Slot1..10**.
Không tự thêm channel/insert hoặc đoán plugin từ tên channel.

`valid=false` nghĩa slot trống **hoặc** plugin không được public API này truy cập.
Sampler đã nạp sample vẫn trả false trên host thử. Khi false không gọi getters
metadata/parameter rồi tạo dữ liệu giả. C1 volume/pan/mute và D steps vẫn dùng
được cho Sampler qua các API riêng đã xác minh.

Tên, số parameter, normalized value lấy từ host. `display` là chuỗi tùy chọn từ
`getParamValueString`; có thể null. Không suy ra Hz/dB, enum hay giá trị mặc định
từ chuỗi. API capability chỉ cho biết hàm sẵn có, không chứng minh mọi parameter
đều ghi được. List trả tối đa16 dòng, thường ít hơn để vừa1024 bytes; luôn theo
`next_start` đến null. Trang parameter không phải snapshot đồng thời của mọi value.

Preset cũ có thể trả số hữu hạn ngoài0..1 dù manual mô tả normalized value.
Khi đó read/list giữ `raw_value`, trả `value=null`, `writable=false` và
`reason="host_value_outside_0_1"`; không clamp hay áp setter. Các parameter khác
vẫn được phân trang bình thường. Giá trị không hữu hạn luôn bị từ chối.

## Luồng ghi và khôi phục

1. Đọc `fl_read_plugin`, đối chiếu tên/index/slot. Phân trang parameter bằng token
   metadata; chọn parameter theo tên thực trả về.
2. Gọi `fl_read_plugin_parameter` cho đúng parameter, lấy **token mới của parameter**.
3. Gọi setter với value0..1 và token đó; cần stopped, Record off, safeToEdit=true.
4. Setter chỉ gọi một lần. Controller đọc lại trong OnIdle, tối đa750ms và không
   vượt deadline request. Chỉ cấp receipt khi metadata và value khớp trong1e-5.
5. Đọc parameter độc lập để kiểm tra. Dùng `fl_revert_edit(edit_id)` khi cần trả
   riêng value cũ; restore cũng kiểm tra và đọc lại.

Ví dụ fixture E, Fruity Balance Volume ở insert2, slot0, parameter1:

```json
{"scope":"mixer","index":2,"slot":0,"parameter":1}
```

Gửi cho `fl_read_plugin_parameter`; sau đó gửi `fl_set_plugin_parameter`:

```json
{"scope":"mixer","index":2,"slot":0,"parameter":1,"value":0.0,"expected_token":"<token từ lần read parameter vừa xong>"}
```

Nếu value đã trong tolerance thì `changed=false`, không gọi setter, không có receipt.
Plugin lượng tử hóa sang value khác ngoài tolerance sẽ trả lỗi xác minh; không
tự thử nhiều giá trị, retry hay rollback. Timeout cũng có thể đã ghi: đọc lại
parameter và xác định hiện trạng trước thao tác tiếp. Chuỗi display không tham gia token.

Receipt dùng chung cache tối đa32 mục với C1/D, mất khi reload controller/load
project/đóng FL. Restore từ chối khi metadata hoặc value sau ghi đã bị thay đổi;
chỉ khôi phục một parameter, không khôi phục preset/chunk/automation hoặc native undo.
Giới hạn identity rất quan trọng: token bảo vệ metadata/session/load epoch/value,
**không phải instance ID bền vững**. Thay plugin cùng loại hoặc preset ẩn mà metadata
và value vẫn giống nhau có thể không bị phát hiện. Chưa xác minh project có automation.

## Nạp plugin, preset và xác minh âm thanh

Không tìm thấy public MIDI API nạp arbitrary plugin/preset theo đường dẫn trong
manual đã đối chiếu. Capability `load_plugin=false`, `load_preset=false`.
`fl_open_plugin` chỉ gọi `channels.showEditor/focusEditor` hoặc `mixer.focusEditor`;
trả `target_machine_verified=false`. Nó không tự click, nạp tệp hay chạy script.

Luồng UI đã thử trên **bản sao project**:

- Replace channel1 bằng 3x Osc qua picker; chọn Fruity Balance ở insert2/Slot1.
- Browser → Channel presets → 3x Osc → kéo **Bassline** vào đúng channel bass.
- Đối chiếu title, channel routing, tên plugin, số parameter và values qua MCP.
- Sampler kick/piano nạp sample có sẵn trong FL bằng dialog Load sample.

Nếu nạp preset thay nhiều thuộc tính, lưu project copy trước; receipt một parameter
không undo toàn bộ preset. Đọc lại inventory/metadata/parameter sau mỗi lần nạp.
Không cung cấp tool chọn preset mù theo tọa độ hay tuyên bố preset API tự động.

`fl_read_audio_levels` trả raw mixer peak snapshot, có thể >1. Meter có độ trễ
giảm dần: vừa đặt gain0 vẫn có vài mẫu dư trước khi về0. Không dùng một mẫu làm
bằng chứng im lặng/clipping toàn bài. `audio_capture=false`: chưa thu PCM, nghe
output thiết bị, đo loudness hay render file; các việc đó thuộc F/G.

Demo `.local/fixtures/phase-e-demo.flp`, pattern9 **E Audio Demo**, 140BPM:
kick Sampler → insert1, bass 3x Osc/Bassline → insert2/Fruity Balance,
piano Sampler → insert17. Dữ liệu nốt kế thừa fixture D (4/4/8), nạp âm và mix mức
cơ bản trên bản sao. Đã đo riêng ba nguồn và phát chung, restore toàn bộ solo,
kết thúc stopped/Record off. DSP test trước khi nạp Bassline: effect Volume .8→0→.8,
đo peak Master giảm về0 ở cuối chuỗi rồi có tín hiệu lại. Không đánh giá chất lượng
âm nhạc hoặc đảm bảo không clipping ngoài khoảng đã lấy mẫu.

## CLI và kiểm thử lại

Nâng cấp bằng `scripts/Install.ps1`, reload controller trong FL, restart MCP client.
Giữ hai cổng MIDI như cũ. Chạy trên bản sao có đúng plugin/parameter; file JSON
CLI dùng tên operation nội bộ và phải có đủ trường, gồm `slot`.

```powershell
.\scripts\Plugin-Assist.ps1 -Operation read_plugin -JsonFile .\plugin-read.json
.\.venv\Scripts\python.exe scripts\Smoke-Plugins.py --output .local\plugin-read-smoke.json
.\.venv\Scripts\python.exe scripts\Smoke-Plugins.py --writes --playback --output .local\plugin-write-smoke.json
```

Nội dung `plugin-read.json`: `{"scope":"channel","index":1,"slot":-1}`.
Helper đọc port từ `.local/mcp.config.json`; không chạy đồng thời với client đang
giữ response port. Smoke mặc định channel1/parameter0, mixer2/slot0/parameter0;
xem `--help` để đổi. `--writes` mới sửa và restore; `--playback` bật phát rồi stop
và làm playhead dịch chuyển. Script không lưu project. Check
`plugin_smoke_verified=true`, `cleanup_errors=[]`; nếu lỗi, đọc lại state trước retry.

Tests gồm schema strict, stale token, guard, deferred write một lần, timeout không
receipt, restore conflict, optional display, Unicode/budget/phân trang, capability,
standalone installer và MCP SDK. Evidence/host/giới hạn: [VALIDATION.md](VALIDATION.md).
Nguồn: [Image-Line MIDI scripting](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/midi_scripting.htm),
[Mixer effect slots](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/mixer.htm).
