# Arrangement và đầu ra — F / 0.8.0

G3/server0.11.0 mở rộng selection/wrap trên server, controller vẫn0.8.0:
[RENDER_PROFILES.md](RENDER_PROFILES.md). Phần dưới ghi hợp đồng gốc F.

F đã thử trên FL Studio 26.1.7.5654/API45: đọc song/Playlist metadata, đổi mode,
seek/restore, Save As rồi mở lại bản sao, xuất và đo WAV thật. Có 8 tools mới,
tổng 51. Đây là pilot có bước UI, chưa có API đọc/ghi clip hoặc export theo path
được xác minh. Không đọc cấu trúc FLP để thay cho public API.

## Đọc và điều khiển qua MIDI

| Tool | Đầu vào và kết quả |
|---|---|
| `fl_read_arrangement()` | `state` và `token` mới: mode0 Pattern/1 Song, position/length ticks, length ms, PPQ, ticks/bar, selection raw, changed flag, project title |
| `fl_list_playlist_tracks(start=1, limit=8)` | Native index1..128, limit1..16; tên/màu raw/mute/solo; theo `next_start` tới null |
| `fl_set_playback_mode(mode, expected_token)` | mode `pattern`/`song`; chỉ toggle native một lần nếu khác; receipt khôi phục mode |
| `fl_set_song_position(position_ticks, expected_token)` | Integer0..2147483647, phải trong song length và đang Song mode; receipt khôi phục vị trí |

Playlist và mixer là hai nhóm track khác nhau. 128 là **cận quét của pilot**,
không phải số track FL có. `total=null`, `clips_available=false`; kết thúc cursor
chỉ có nghĩa đã quét hết phạm vi này. Không suy ra track trống từ metadata.

`project_title` là metadata có thể rỗng, không phải tên file/path hay ID project.
Selection giữ nguyên raw value; trên fixture không chọn vùng trả -1/-1. PPQ96,
ticks/bar384 đã đọc thực. Chín bars cho native song length3455 ticks và15424ms;
WAV dài15.428571s. Getter host ở đây trả tick cuối; giữ số raw, không cộng/bớt
để giả lập một API thời lượng khác. Position dùng absolute ticks, khác
`fl_read_state.song_position_normalized`.

Đọc arrangement ngay trước mỗi lệnh ghi và truyền token của lượt đọc đó. Token
ràng buộc snapshot/session/load epoch, không chứng minh nội dung clip hay identity
file. Yêu cầu stopped, Record off, safeToEdit và không có write đang xác minh.
Sau apply, OnIdle đọc lại trước khi cấp receipt; không retry setter. No-op không
gọi setter, không có receipt. Timeout có thể đã ghi: đọc lại trước quyết định tiếp.

`fl_revert_edit(edit_id)` khôi phục **riêng mode hoặc riêng position**, kiểm tra
context song/mode/giá trị hiện tại. Khôi phục mode không trả lại playhead cũ.
Receipt dùng chung cache32, mất khi load/reload. Không có native undo hoặc bảo đảm
khôi phục clip. Thay đổi UI xen giữa có thể làm token/receipt conflict.

## Save As và render có bước UI

1. Đối chiếu project thử, stopped/Record off. Chọn pattern/clip trong Playlist
   bằng UI rồi đặt clip. Dropdown clip nguồn có thể khác current pattern của API;
   kiểm tra tên trên clip thực và đọc lại song length. Không có tool click/drag mù.
2. Gọi `fl_prepare_project_copy(label="my-demo")`. Label1..48 ký tự ASCII
   chữ/số/`_`/`-`, bắt đầu bằng chữ/số. Trả `executed=false`, job ID và
   `save_as_path` duy nhất, chưa có file.
3. Trong FL, **File > Save as / Ctrl+Shift+S**, dùng đúng path. Sau khi xong gọi
   `fl_collect_project_copy(job_id)`. Nó kiểm tra file không rỗng, size và SHA256;
   `file_verified=true`, **content_verified=false**. Không xác nhận cấu trúc FLP.
4. Mở lại **đúng bản sao** bằng File > Open; đối chiếu clips/channels/instruments
   và đọc arrangement. Đây là bước xác minh UI riêng, collect không tự mở file.
5. Gọi `fl_prepare_render(project_job_id, sample_rate=44100, channels=2,
   max_silence_seconds=2.0)`. Cần copy đã collect, hash chưa đổi, Song không rỗng
   <=600s, changed_flag0, stopped/Record off, không có timeline selection dương.
6. Xác nhận bản sao đúng đang mở. **File > Export > Wave file / Ctrl+R**, nhập
   `export_path` vừa nhận. Kiểm tra **Full song, Cut remainder, WAV integer
   PCM16/24-bit integer**, sample rate và mono1/stereo2 đúng yêu cầu. Tắt split mixer tracks
   và các format phụ. Sample rate kiểm tra trong Audio Settings; prepare không đổi
   setting hoặc tự nhấn Start.
7. Đợi export hoàn tất rồi gọi `fl_collect_render(job_id)`. Đọc `checks` và
   `audio_verified`; false cần xem nguyên nhân và tạo job mới sau khi điều chỉnh.
   Giữ file cũ, không render đè vào path đã collect.

Prepare không lưu/render/chạy UI. Các tool collect ghi journal nên được đánh dấu
write trong MCP, dù không sửa audio/project. Mỗi job có thư mục UUID32 và tên file
cố định `project.flp` hoặc `render.wav`; tool không nhận arbitrary output path.
Toàn bộ root do `FL_MCP_ARTIFACT_ROOT` cấu hình, trên máy nghiệm thu là
`C:\Projects\fl-studio-mcp\.local\artifacts`. Giới hạn128 jobs/root, TTL3600s; file hết hạn
vẫn giữ để xem thủ công. Trước khi chuyển root, giữ lại output cần dùng. Không có
tự dọn/xóa hoặc overwrite. Path redirect/symlink bị từ chối; thu lại file đã đổi
hash cũng bị từ chối. Không dùng lại IDs của biên bản mẫu.

## WAV được xác minh đến đâu

Collector đọc WAV **integer PCM16/24/32, mono/stereo, 8k–192k Hz**, <=600s/512MiB,
không chấp nhận float/compressed/truncated. Fingerprint trước/sau giữ file ổn định
trong lượt đọc. Sáu tiêu chí của `audio_verified`:

- Rate và số channel khớp yêu cầu.
- Duration chênh không quá50ms so với native song_length_ms lúc prepare.
- RMS>1e-6; không có mẫu chạm hai endpoint integer full scale.
- Khoảng yên dài nhất <=max_silence_seconds (0..600), threshold amplitude1e-4.

Trả frames, duration, channel/sample peak, RMS/dBFS, silence đầu/cuối/dài nhất,
size/hash; lỗi số đo giữ evidence và journal phase `needs_review`. Một bài có
khoảng nghỉ chủ ý có thể cần giới hạn silence lớn hơn. Hợp đồng thời lượng F dùng
Cut remainder; không suy ra thiếu tail là lỗi nội dung nhạc.
G2 thêm leave với cận duration riêng,
xem [AUDIO_QUALITY.md](AUDIO_QUALITY.md). Selection/wrap theo hợp đồng G3 riêng.

`audio_verified` chỉ xác nhận các tiêu chí trên. `listened=false`,
`true_peak_or_loudness_measured=false`, `content_matches_project_verified=false`
và `target_machine_verified=false`: hash nguồn không chứng minh FL đã render đúng
project ấy. Vẫn cần đối chiếu UI và nghe kiểm tra trước khi dùng như bản nhạc cuối.
Collector không đo LUFS/true peak; G2 đo riêng bằng `fl_analyze_render`.
Không chứng nhận mọi dạng clipping hoặc chất lượng mix.

## CLI và kiểm thử

Hai helper PowerShell đọc config MIDI/root đã sinh. Tạo file JSON `{}` cho read:

```powershell
[IO.File]::WriteAllText((Join-Path $PWD '.local\arrangement-read.json'), '{}')
.\scripts\Arrangement-Assist.ps1 -Operation read_arrangement -JsonFile .local\arrangement-read.json
.\scripts\Artifact-Assist.ps1 -Action prepare-copy -Label my-demo
.\scripts\Artifact-Assist.ps1 -Action collect-copy -JobId JOB_ID_RETURNED_ABOVE
.\scripts\Artifact-Assist.ps1 -Action prepare-render -JobId PROJECT_JOB_ID -SampleRate 44100 -Channels 2
.\scripts\Artifact-Assist.ps1 -Action collect-render -JobId RENDER_JOB_ID
```

Thay placeholder bằng ID của lượt prepare hiện tại; thực hiện các bước UI trước
collect tương ứng. CLI tương đương `python -m flstudio_mcp arrangement OP
--json-file FILE` và `python -m flstudio_mcp artifact ACTION ...`. Không chạy
đồng thời client/probe khác giữ cùng response port. Artifact tools không khả dụng
trong simulation; không tạo file giả để báo thành công.

`scripts/Smoke-Arrangement.py` mặc định chỉ đọc, quét metadata1..128. Trên bản sao
thử có Song, `--writes --playback` kiểm tra mode/no-op/stale-token/restore,
seek một beat/restore, từ chối ghi khi phát, stop và báo cleanup. Không đặt clip,
Save As hoặc render tự động. Có thể làm dirty flag/playhead thay đổi; xem kết quả
cuối trước khi lưu. Unit/MCP tests bảo vệ các guard, bounds và WAV hỏng/không đạt.
Phạm vi live và đường dẫn output mẫu: [VALIDATION.md](VALIDATION.md).

Nguồn chính: [MIDI scripting](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/midi_scripting.htm),
[File menu](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/menu_file.htm),
[Export](https://www.image-line.com/fl-studio-learning-content/fl-studio-online-manual/html/fformats_save_export.htm).
