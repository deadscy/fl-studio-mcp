# G2 — Đo audio và render giữ đuôi / server 0.10.0

Hợp đồng G2 bên dưới được giữ làm lịch sử. G3/server0.11.0 có61tools, thêm wrap,
selection và probe tương thích: [RENDER_PROFILES.md](RENDER_PROFILES.md).

Bản này có 60 MCP tools; controller giữ 0.8.0/protocol1. Hai tools mới chạy ở
server, không thêm API FL hoặc thực thi mã trong DAW. Đã kiểm thử trên FL
26.1.7.5654/API45, Windows x64, cùng demo G1 đã được người dùng nghe duyệt.

## Cài và xác minh bộ đo

`scripts/Install.ps1` cài `requirements.lock`, gồm `imageio-ffmpeg==0.6.0`.
Wheel Windows của dự án ImageIO chứa FFmpeg; không tải executable khi gọi tool.
Nếu tự cài package, dùng `pip install -e ".[analysis]"`, hoặc cung cấp FFmpeg có
filter loudnorm. Tài liệu upstream: [ImageIO FFmpeg](https://github.com/imageio/imageio-ffmpeg).

Thứ tự chọn engine: `FL_MCP_FFMPEG` (đường dẫn tuyệt đối, nếu đặt thì lỗi không
tự fallback), FFmpeg trên PATH, sau đó executable qua `imageio_ffmpeg.get_ffmpeg_exe()`.
Biến môi trường của ImageIO cũng có thể tác động bước cuối theo upstream.
Config CLI/installer/helper giữ `FL_MCP_FFMPEG` nếu đã cấu hình. Không cần đổi
MIDI/Piano root hoặc cài lại controller. Restart MCP client để nhận 60 tools.

`fl_audio_analysis_capabilities()` chạy `-version` và `-h filter=loudnorm`, trả
available, version, SHA256/size executable, filter, policy mono và giới hạn.
Engine thiếu/lỗi trả `available=false`; không có số đo giả. `doctor` cũng có
trường `audio_analysis`, độc lập với trạng thái MIDI.

Host nghiệm thu dùng FFmpeg **7.1-essentials_build-www.gyan.dev**, binary SHA256
`2ce797a0f88d7f067180338fb227f7b1928ea727bd9a4d7a1d022f7c52af71a3`.
Đây là build cố định được kiểm thử, không phải tuyên bố bản mới nhất.

## Đo WAV đã collect

1. Gọi capabilities, rồi `fl_analyze_render(job_id)` với ID render thuộc root đã cấu hình.
2. Tool xác minh manifest, hash WAV và source copy; WAV phải đã collect.
3. Chạy một pass `loudnorm` với output vào null. Chỉ đọc **input_i, input_tp,
   input_lra, input_thresh**; tuyệt đối không dùng output_* làm số đo file gốc.
4. Trả LUFS integrated, true peak dBTP, LRA LU, gating threshold và sample peak
   riêng. Ghi `analysis.json` bằng atomic replace, kiểm tra lại hash input/engine.

Theo [tài liệu FFmpeg loudnorm](https://ffmpeg.org/ffmpeg-filters.html#loudnorm),
chế độ dynamic dùng luồng 192kHz để phát hiện true peak. Các target trong filter
chỉ điều khiển output bị bỏ đi; file WAV không được normalize hoặc thay đổi.
Mono đo như một channel (`dual_mono=false`), stereo tính năng lượng cả hai channel.
So sánh file mono với stereo cần lưu ý policy này.

Các giá trị `-inf` cho silence/below gate được đổi thành JSON null với status
`silent_or_below_gate`, không biến thành 0 LUFS. LRA của clip ngắn có thể bằng 0;
không diễn giải thành toàn bộ chất lượng động học của bài.

Giới hạn WAV như collector: integer PCM16/24/32, mono/stereo, 8–192kHz,
<=600 giây/512MiB. FFmpeg timeout120s mỗi pass phân tích, probe10s/lệnh,
diagnostic tối đa64KiB, không shell/stdin/UI window. Tổng thời gian còn gồm
quét PCM và fingerprint. Không có input path/filter/command tùy ý từ MCP.

Prepare/collect vẫn hết hạn sau3600s. Riêng analysis cho phép **job đã collect
hết hạn**, sau khi kiểm tra lại source/WAV, để đo archive G1. Không sửa TTL,
job.json hay journal cũ. Chạy lại analysis chỉ thay báo cáo dẫn xuất analysis.json.
Review của workflow mới nhận báo cáo khớp hash nếu có; workflow đã completed
không bị cập nhật ngược. Báo cáo cục bộ không phải chữ ký xác thực chống sửa có chủ ý.

Collector vẫn trả `true_peak_or_loudness_measured=false` vì nó chỉ đo PCM.
Kết quả tool analysis có cờ đo riêng; `audio_verified` không được tự nâng cấp.
`listened=false`, `mastering_approved=false`, source identity và tail completeness
không được chứng minh bằng các số này. Không tự chọn LUFS mục tiêu, tăng gain,
limiter hoặc ghi lại kết quả nghe của người dùng cho bản render mới.

## Hai profile render

`fl_prepare_render` thêm `tail_mode="cut"|"leave"` và `max_tail_seconds=10.0`
(>0..60). Mặc định cut tương thích F/G1; manifest cũ thiếu hai trường cũng dùng cut.
Các precondition clean Song, stopped/Record off, không selection vẫn giữ.

| Profile | Thiết lập cần chọn trong FL | Kiểm tra duration |
|---|---|---|
| cut | Full song / Cut remainder | Chênh native length tối đa50ms |
| leave | Full song / Leave remainder | Từ native length−50ms đến native length+max_tail+50ms |

Leave yêu cầu tổng song+max_tail<=600s. Silence limit vẫn áp dụng cả file;
đặt giới hạn phù hợp trước render, không sửa kỳ vọng sau khi thấy kết quả.
Native length của demo là31,995s (inclusive last tick); Cut WAV thực tế32,000s.
`extra_duration_seconds` là chênh với native length, không tự chứng minh toàn bộ tail.

[Manual export FL](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/fformats_save_export.htm)
mô tả Leave kéo dài để thu phần âm còn ngân. Máy vẫn không đọc setting export;
`tail_mode_machine_verified=false`, `tail_complete_verified=false`. Người/agent
phải quan sát Full song/Tail/PCM/rate/channels, rồi nhấn Start qua UI.
G2 chưa hỗ trợ wrap/selection; G3 đã mở rộng với hợp đồng riêng ở link đầu tài liệu.
Float WAV vẫn chưa được hỗ trợ. Khi export FL, chọn16/24-bit integer;32-bit của FL là float.

## Lệnh sử dụng và kiểm thử

```powershell
.\scripts\Artifact-Assist.ps1 -Action analysis-capabilities
.\scripts\Artifact-Assist.ps1 -Action analyze-render -JobId COLLECTED_RENDER_ID
.\scripts\Artifact-Assist.ps1 -Action prepare-render -JobId COLLECTED_COPY_ID -TailMode leave -MaxTailSeconds 10 -MaxSilenceSeconds 5
.\scripts\Artifact-Assist.ps1 -Action collect-render -JobId NEW_RENDER_ID
.\.venv\Scripts\python.exe scripts\Verify-Audio-Engine.py --output-dir .local\new-engine-check
.\.venv\Scripts\python.exe scripts\Smoke-Audio.py --job-id COLLECTED_RENDER_ID --output .local\audio-smoke.json
```

Thay placeholders bằng ID thật. Verify tạo thư mục mới, giữ WAV tổng hợp/report,
kiểm tra mono1kHz, stereo +3,01LU, gain gấp đôi +6,02LU, silence và intersample
peak. Đây là sanity checks có tolerance, **chưa chạy toàn bộ bộ chuẩn EBU** và
không phải chứng nhận conformance. Smoke dùng MCP stdio thật, đọc native FL,
đo jobs sở hữu và xác minh state không đổi; không ghi DAW.

## Kết quả thực tế

| Render | Giây | LUFS-I | True peak dBTP | LRA LU |
|---|---:|---:|---:|---:|
| G1 đã nghe duyệt | 32,000 | −33,22 | −15,23 | 6,2 |
| G2 Cut | 32,000 | −33,22 | −15,23 | 6,2 |
| G2 Leave | 36,526 | −33,21 | −15,23 | 6,3 |

Cả hai bản G2 đạt sáu tiêu chí PCM. Chưa nghe duyệt riêng bản Leave; không tự
chuyển nhận xét G1 sang file mới. Không chỉnh mix vì chưa có yêu cầu âm lượng
mục tiêu. Project/source/WAV/journal G1 và các fixture cũ được giữ nguyên.
Evidence/IDs/hash và giới hạn: [VALIDATION.md](VALIDATION.md).
