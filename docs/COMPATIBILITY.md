# Tương thích — server 1.2.0 / I4

I4 thêm 3 tools khi bật riêng cùng I3, tổng 72. Đã nghiệm thu workflow Full song
trên host FL 26.1/API 45 và Python 3.12.16. [Phạm vi I4](DELIVERY_WORKFLOW.md)

I3:64tools mặc định,69khi bật backend UI optional; Windows file dialog được thử
trên Python3.12.16/FL26/API45. Render settings/plugin selector vẫn assisted UI.
Đây chưa là chạy lại toàn bộ ma trận H3 dưới interpreter mới.
[DESKTOP_BACKEND.md](DESKTOP_BACKEND.md) ghi kết quả và giới hạn.

Mặc định MIDI giữ64tools/controller0.8.0. I1 thêm backend file thử nghiệm,
chưa nghiệm thu tương đương toàn bộ workflow: [FILE_BRIDGE.md](FILE_BRIDGE.md).
Số61tools bên dưới là mốc lịch sử G4, không phải inventory hiện hành.

**H3/1.0.0rc1:** fresh regression trên copy riêng xác nhận lại Serum2 Main Vol,
Supermassive Mix ở PPQ192/ramp; 3x Osc Osc1panning và Fruity Balance Volume ở
PPQ96. Mỗi lượt ghi có read độc lập và receipt restore. Piano PPQ192 đã thử
append, edit pitch/time/velocity/pan/mute và restore, rồi Save As/reopen/read
đủ score16nốt khớp nguyên bản. Không mở rộng kết luận sang mọi parameter/VST.
Raw reports trong `.local/h3-live/`; trạng thái RC: [RELEASE_CANDIDATE.md](RELEASE_CANDIDATE.md).

Ngày24/10/2026: Windows x64, Python3.10.11, FL Studio26.1.7.5654/API45.
Controller0.8.0/protocol1 và61tools MCP giữ nguyên. G4 bổ sung công cụ kiểm thử,
report và bằng chứng chạy thật; không thêm interface FL chưa xác minh.

## Ma trận quan sát

| Cấu hình | Đã thử | Phạm vi kết luận |
|---|---|---|
| Stock3x Osc/Fruity Balance, PPQ96 | Đọc/ghi/restore và audio ở E–G3 | Giữ bằng chứng cũ, không suy sang mọi stock plugin |
| Serum2.1.5 VST3, Init | Nạp qua UI, đọc bank, Main Vol0.5→0.375→0.5, đọc độc lập/receipt restore | Chỉ parameter0 Main Vol được thử ghi |
| ValhallaSupermassive5.0.0 VST3, Default/Gemini | Nạp qua UI, đọc bank, Mix0.5→0.375→0.5, đọc độc lập/receipt restore | Chỉ parameter0 Mix được thử ghi |
| Hai VST trên, PPQ192,120BPM | Save As/mở lại, đọc parameter, Full song/Cut/WAV16-bit | WAV32s đạt6tiêu chí PCM, có LUFS/true peak |
| Hai VST trên, PPQ192, tempo120→160BPM | Tạo ramp bằng UI, Save As/mở lại, Full song/Cut | Native27.616s, WAV27.617800s, duration đạt dung sai50ms |
| Tempo ramp trên, selection bars5–9 | Save As/mở lại, raw3072..6144, prepare token, Song selection/Cut | WAV7.114444s, kỳ vọng operator7.114365s đặt trước, đạt PCM |
| Sampler | Có âm ở demo, plugin API trả valid=false | Dùng API channel/steps phù hợp; không giả parameter plugin |

Đây là một host và các phiên bản/preset cụ thể. C3 note editing ở PPQ192,
mọi parameter VST, preset khác, sidechain/multi-output, project lớn và host khác
chưa được nghiệm thu riêng. Phần này được ghi là chưa xác minh trong phạm vi1.0;
kiểm thử độ bền/project lớn tiếp tục ở H1 theo ma trận được chọn.

## Bank parameter lớn và probe theo khoảng

Cả hai VST3 trả host parameter_count4240. Probe đã đọc hai khoảng0..255 và
4096..4239; phần giữa chưa được quét đầy đủ. Các mục cuối có tên MIDI Channel
Aftertouch của host/wrapper. Số host trả không chứng minh có4240control riêng
trong giao diện plugin, hoặc mọi chỉ mục đều có ý nghĩa/ghi được.

`inspect_plugin`/`Probe-Compatibility.py` hỗ trợ `parameter_start`, giới hạn
1..256mục/lượt, luôn kiểm tra tiến triển trang/index/total và đọc lại metadata.
Report có start/end/count, số mục chưa có tên, complete inventory riêng; một
khoảng cuối chạm hết bank vẫn không được đánh dấu là đã đọc toàn bộ bank.
Giá trị normalized không tự chứng minh khả năng ghi; không tự clamp raw values.

Smoke-Plugins.py cũng dùng bounded probe (mặc định128, --parameter-limit tối đa256),
bỏ giả định cũ host parameter_count không vượt4096. Report giữ complete inventory
riêng thay vì quét không giới hạn rồi tuyên bố toàn bộ plugin đã qua kiểm thử.

```powershell
.\.venv\Scripts\python.exe scripts\Probe-Compatibility.py --channel 1 --effect 2:1 --parameter-limit 256 --output .local\compat-first-new.json
.\.venv\Scripts\python.exe scripts\Probe-Compatibility.py --channel 1 --effect 2:1 --parameter-start 4096 --parameter-limit 144 --output .local\compat-last-new.json
```

Chọn index/slot từ inventory mới; ví dụ trên là fixture G4. Mỗi output phải là
đường dẫn mới. Probe chỉ đọc, không nạp plugin, ghi parameter hoặc render.

## Thử một parameter có kiểm soát

Trên bản sao project thử, stopped/Record off, đối chiếu UI và tên parameter:

```powershell
.\.venv\Scripts\python.exe scripts\Probe-Parameter-Roundtrip.py --scope channel --index 1 --parameter 0 --plugin-name "Serum 2" --parameter-name "Main Vol" --value 0.375 --output .local\serum-roundtrip-new.json
.\.venv\Scripts\python.exe scripts\Probe-Parameter-Roundtrip.py --scope mixer --index 2 --slot 1 --parameter 0 --plugin-name ValhallaSupermassive --parameter-name Mix --value 0.375 --output .local\supermassive-roundtrip-new.json
```

Script gọi capabilities trước, kiểm tra đúng tên/metadata/value, ghi đúng một lần,
đọc độc lập, khôi phục bằng receipt và đọc độc lập lần nữa. Report được reserve
trước khi kết nối; checkpoint atomic + fsync trước mỗi mutation giữ receipt.
Nếu lỗi/timeout/conflict: needs_review + recovery read, không retry hay tự ghi
cleanup sau lỗi. Chỉ quyết định xử lý tiếp từ state hiện tại và receipt còn hợp lệ.
Một roundtrip passed không chứng minh preset/chunk/automation hoặc toàn plugin.
Dirty flag có thể đổi sau write/restore; script không tự save project.

## PPQ, tempo map và duration

PPQ96→192 đổi song ticks6143→12287 và ticks_per_bar384→768. Bars5–9 tương ứng
raw1536..3072 ở G3 và3072..6144 ở G4. Server vẫn giữ raw; không áp công thức từ
hai trường hợp này cho host/project bất kỳ.

Tempo ramp được tạo bằng UI: điểm đầu120BPM tại bar1, điểm cuối160BPM tại bar17.
Whole-song native length phản ánh ramp trên fixture này. UI export hiển thị
Full song16bars/0:28; WAV thực tế27.617800s. Không coi số giây nguyên ở UI là
duration chính xác tới50ms, hoặc tự nới dung sai của collector cho số hiển thị đó.

Vùng5–9 có kỳ vọng operator tính trước từ chính fixture đã đặt:16beats, tempo
130→140BPM, dBPM/dbeat0.625, thời gian96×ln(140/130)=7.114365s. Đây là tham chiếu
fixture ngoài server, không phải API đọc tempo map. UI hiển thị Song selection,
4bars/0:08; WAV7.114444s. Sai số79microseconds, kỳ vọng không sửa sau render.
Nếu chỉ biết số giây nguyên ở UI và chưa biết duration đủ chính xác, giữ
needs_review; không đo WAV rồi lấy kết quả đó làm expectation để tự cho pass.

G4 không thêm automation CRUD bằng MIDI, không phân tích binary/FLP hay dùng REA.
Chưa có nhu cầu loudness đích nên không đổi gain/normalize/mastering.
Float WAV, chứng nhận EBU và render automation tổng quát chưa nằm trong nghiệm thu.

## Evidence và giới hạn phát hành

Raw calls/report: `.local/g4-live/`; audit `.local/phase-g4-evidence.json`.
Nguồn và WAV có job/path/hash riêng trong `.local/artifacts/`, không ghi đè G1–G3.
FLP/WAV source identity vẫn cần người/agent đối chiếu UI; numeric checks không
chứng minh active path, nội dung đúng nguồn hoặc chất lượng nghe.
Các WAV G4 giữ listened=false/mastering_approved=false; lời duyệt loop G3 chỉ
áp dụng cho job G3 đã ghi nhận.

Đích1.0: Windows/host/API và plugin/parameter/profile trong ma trận đã công bố,
workflow có giám sát, PCM16/24-bit. Các bước chạy Piano Roll script, đặt clip,
nạp plugin/preset, Save As và export tiếp tục cần UI. H1/H2/H3 kiểm thử phục hồi,
cài đặt và release candidate trước khi phát hành1.0; G4 không tự tuyên bố1.0.

Biên bản: [VALIDATION.md](VALIDATION.md). Kế hoạch còn lại: [ROADMAP.md](ROADMAP.md).
