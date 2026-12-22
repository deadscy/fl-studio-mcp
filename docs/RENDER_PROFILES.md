# G3 — Render loop, selection và tương thích / server 0.11.0

G3 có61tools, controller0.8.0/protocol1 giữ nguyên. Thêm
`fl_prepare_selection_render` và tail mode `wrap` cho các job export qua UI.
Không thêm API native, tự chọn vùng hay tự nhấn Start. Bản này không chỉnh
loudness/mix vì chưa có mức đích hoặc nhận xét nghe mới của người dùng.

## Hợp đồng render

| Scope / tool | Duration nguồn | Điều kiện thêm |
|---|---|---|
| Whole song / `fl_prepare_render` | Native song_length_ms | Không có timeline selection dương |
| Selection / `fl_prepare_selection_render` | `selection_duration_seconds` do operator dự kiến | Vùng dương, token arrangement còn khớp |

Cả hai cần Song không rỗng <=600s, stopped/Record off, changed_flag0, copy đã
collect còn TTL/hash đúng. Prepare cấp path UUID mới, `executed=false` và các bước
UI; không chứng minh active source path hoặc setting export. Không render đè
file đã collect. TTL3600s,128jobs/root, WAV<=600s/512MiB như G2.

| Tail | Duration collector chấp nhận | Thiết lập phải đối chiếu qua UI |
|---|---|---|
| cut | Expected ±50ms | Cut remainder |
| wrap | Expected ±50ms | Wrap remainder |
| leave | Expected−50ms .. expected+max_tail+50ms | Leave remainder |

Leave giữ max_tail>0..60s, tổng expected+max_tail<=600s. Các tiêu chí rate,
channels, RMS, full-scale và silence của G2 vẫn áp dụng. Manifest F/G1/G2 không
có scope dùng `song`, không có tail dùng `cut`. Job và journal lịch sử không bị sửa.

Theo [FL export manual](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/fformats_save_export.htm),
Wrap đưa phần âm ngân của bar cuối về đầu render; âm kéo từ trước bar cuối có
thể không được wrap. Đúng duration không chứng minh loop nghe liền mạch.
Collector luôn giữ `loop_seam_listened=false`, `tail_mode_machine_verified=false`,
`scope_machine_verified=false`, `tail_complete_verified=false`. Đánh giá nghe là
bước riêng; LUFS/true peak cũng không xác nhận chất lượng loop.

## Quy trình selection

1. Trên project thử, chọn clip trong Playlist rồi dùng **Ctrl+Enter** để chọn
   time quanh clip. **Ctrl+D** bỏ chọn. Đây là thao tác UI công khai, xem
   [Playlist manual](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/playlist.htm).
2. Nếu FL báo changed_flag1, tạo **project copy job mới**, Save As và collect;
   không Save lên source đã collect vì sẽ đổi hash. Mở lại copy, đối chiếu vùng.
3. Đọc `fl_read_arrangement()`. Giữ token mới và raw start/end để đối chiếu.
4. Gọi `fl_prepare_selection_render(project_job_id, expected_token,
   selection_duration_seconds, tail_mode="cut"|"leave"|"wrap", ...)`.
   Các tham số rate/channels/silence/max_tail như prepare whole song.
5. Ctrl+R, dùng export_path mới. Đối chiếu **Song selection**, số bars/Total time,
   tail, WAV **16/24-bit integer**, stereo/mono và sample rate. Nếu duration
   không khớp kỳ vọng, hủy và tạo job mới với kỳ vọng đã xác minh trước render.
6. Start, chờ hoàn tất, `fl_collect_render(job_id)`, rồi `fl_analyze_render(job_id)`
   nếu cần LUFS/true peak. Máy kiểm tra file, không nghe thay người dùng.

API [arrangement.selectionStart/End](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/midi_scripting.htm)
không ghi đơn vị rõ. Trên host thử PPQ96/ticks_per_bar384, vùng bars1–17 trả
raw0..6144; bars5–9 trả1536..3072. Đây là quan sát host này, chưa thử PPQ khác.
Server vẫn lưu raw, không tự đổi sang giây qua BPM vì có thể có tempo automation.
`duration_source="operator_expectation"` là kỳ vọng, không phải phép đo native.
Token ràng buộc context tại lúc prepare; thay context sau đó vẫn cần đối chiếu UI.

Workflow `fl_song_*` yêu cầu **whole song** ở checkpoint render. Selection WAV
không thể hoàn thành bước render cả bài dù numeric checks của vùng ấy đều đạt.

FL hiện có lựa chọn32-bit **float** trong export; collector chưa hỗ trợ float.
Khả năng đọc integerPCM32 của thư viện/test không phải claim FL có tùy chọn đó.
Trong pilot chỉ hướng dẫn chọn16/24-bit integer đã quan sát thực tế.

## CLI

```powershell
.\scripts\Artifact-Assist.ps1 -Action prepare-render -JobId COPY_ID -TailMode wrap
.\scripts\Artifact-Assist.ps1 -Action prepare-selection-render -JobId COPY_ID -ExpectedToken TOKEN_FROM_READ -SelectionDurationSeconds 8 -TailMode cut
.\scripts\Artifact-Assist.ps1 -Action collect-render -JobId RENDER_ID
.\scripts\Artifact-Assist.ps1 -Action analyze-render -JobId RENDER_ID
```

Thay placeholders bằng ID/token hiện tại. CLI tương đương có action
`artifact prepare-selection-render --expected-token ... --selection-duration-seconds ...`.
Helper dùng config/env hiện tại, không đổi MIDI/Piano/FFmpeg roots. Cài nâng cấp
bằng installer hiện có, restart MCP để nhận61tools; không cần cập nhật controller.

## Probe tương thích

```powershell
.\.venv\Scripts\python.exe scripts\Probe-Compatibility.py --channel 0 --channel 1 --effect 2:0 --output .local\new-compatibility.json
```

Probe chỉ đọc plugin đang nạp, tối đa16refs và256parameters/ref (mặc định128),
phân trang theo ngân sách thực. Report mới không overwrite report cũ; có metadata,
host/API, trạng thái trước/sau, số normalized/raw và phần inventory còn thiếu.
Không load plugin/preset, mở editor, ghi parameter hoặc render. Thay target giữa
lượt probe thành needs_review; slot/API không truy cập được ghi unavailable_or_empty.
`write_tested=false`, `render_tested=false` luôn giữ cho report này.

Trên demo hiện có: 3x Osc114parameters (112normalized,2raw ngoài0..1), Fruity
Balance2parameters normalized. Hai channel Sampler không được plugin API cung
cấp; mixer17slot0 trống. Không suy ra plugin của slot trống hay mọi VST khác.
Chỉ một host đã thử, chưa có bằng chứng mới cho plugin bên thứ ba.

Biên bản, WAV/hash và phần cần nghe riêng: [VALIDATION.md](VALIDATION.md).
Đo LUFS/true peak và policy archive: [AUDIO_QUALITY.md](AUDIO_QUALITY.md).

Ngày24/10/2026, người dùng đã nghe và đánh giá đạt loop selection Wrap8s/24-bit,
job `de511af9c8584f3a8ce5f3928681e7ac`. Biên nhận nghe gắn hash WAV riêng trong
`.local/g3-live/listening-user-approval.json`; không đổi cờ lịch sử của collector
hoặc áp dụng lời duyệt cho các WAV khác. Các chặng đến1.0: [ROADMAP.md](ROADMAP.md).
