# G1 — Kế hoạch bài và journal / server 0.9.0

Tài liệu này mô tả hợp đồng G1. G2/server0.10.0 có60tools, controller vẫn0.8.0;
thêm phép đo audio riêng và profile leave: [AUDIO_QUALITY.md](AUDIO_QUALITY.md).
Review mới đính kèm analysis khớp hash nếu có; không cập nhật ngược workflow đã
completed hoặc đổi kết quả nghe G1. Có số đo không tự chuyển listening sang passed.
G3/server0.11.0 có61tools và từ chối render scope selection tại checkpoint cả bài;
chi tiết [RENDER_PROFILES.md](RENDER_PROFILES.md).

G1 kết hợp các tools A–F bằng một kế hoạch có cấu trúc và journal bền qua restart.
Journal **không tự gọi lệnh ghi DAW, chạy script UI hoặc retry**. Người/agent bắt
đầu một bước, thực hiện tools/UI riêng rồi gửi bằng chứng để checkpoint đọc lại.
Server0.9.0 có58tools; MIDI controller giữ0.8.0/protocol1 vì không thêm API native.

## Tools

| Tool | Vai trò |
|---|---|
| `fl_song_validate_plan(plan)` | Kiểm tra schema, nội dung và bố cục; pure, chưa đối chiếu host |
| `fl_song_create(plan)` | Đọc host stopped/Record off, tạo UUID journal; chưa thực thi kế hoạch |
| `fl_song_list(start=0,limit=8)` | Tìm lại workflow ID sau restart/mất phản hồi; theo next_start |
| `fl_song_status(workflow_id)` | Đọc plan, revision, bước đã xác minh và pending attempt từ local |
| `fl_song_begin(workflow_id,expected_revision,step_id)` | Ghi pending attempt trước thao tác ngoài; trả executed=false |
| `fl_song_checkpoint(workflow_id,expected_revision,attempt_id,evidence)` | Kiểm tra native/owned evidence của đúng bước rồi ghi journal |
| `fl_song_recover(workflow_id,expected_revision,action="observe")` | Đọc host mới; giữ pending. `abandon` đóng journal, không undo/xóa file |

Chỉ validate dùng được trong simulation. List/status không cần gọi FL nhưng cần
server cấu hình real mode. Tất cả thao tác ghi journal dùng file lock và revision
expected. Có128workflow/root,256events/workflow, file tối đa4MiB. Ghi atomic qua
file tạm, checksum nội dung và chuỗi hash event giúp phát hiện file hỏng; không
phải cơ chế xác thực chống người khác sửa có chủ ý. Journal không hết hạn tự động.
File hỏng được list báo riêng để vẫn tìm được workflow khác; không sửa/xóa tự động.
Danh sách sắp theo UUID, phân trang không phải snapshot đóng băng qua thêm workflow.

## Kế hoạch G1

Pilot cố định4/4,16–32bars, PPQ phải khớp host. Plan gồm:

- `label`:1..48ASCII chữ/số/`_`/`-`; `tempo_bpm`:10..522; `ppq`:1..9600.
- `voices`:1..5 role và channel toàn cục khác nhau; tên channel/mixer expected,
  mixer index, volume0..1 và pan-1..1. Không tự tạo/nạp instrument hay mixer.
- `patterns`:1..8slot khác nhau trong1..999, tên,1..4bars; mỗi pattern khai đủ
  mọi voice. Mỗi part chọn **notes hoặc steps**, không cả hai.
- Notes dùng schema append Piano Roll, tối đa512/score; time/length phải trong
  pattern. Notes[] là score trống. Steps là boolean, đúng bars×16, tối đa64.
- `sections`:4..8đoạn theo thứ tự, có intro/main/variation/outro, pattern tham chiếu,
  repeats1..32 và Playlist track1..128. Bố cục nối tiếp không chồng; start/end bar
  được tính từ đầu. Mọi pattern trong plan phải được dùng.

Validate không chứng minh slot trống, plugin phù hợp, source path hay project
identity. Không suy ra ngữ nghĩa nhạc cụ từ tên channel. Mẫu có thể tái tạo bằng:

```powershell
.\.venv\Scripts\python.exe scripts\Build-G1-DemoPlan.py > .local\demo-plan.json
.\scripts\Song-Assist.ps1 -Action validate -JsonFile .local\demo-plan.json
.\scripts\Song-Assist.ps1 -Action create -JsonFile .local\demo-plan.json
```

Builder chỉ sinh JSON, không sửa FL. Demo mặc định dùng các channel/stock assets
của E fixture; `keys` chứa hợp âm và melody trên cùng piano channel, không phải
bốn plugin độc lập. Máy/project khác phải sửa bindings theo inventory thật trước.
Sau create, plan bất biến. Muốn đổi nội dung/mix dự kiến, giữ journal cũ và tạo
workflow mới; G1 chưa có sửa plan hay quay lại bước trước đã verified.

## Bắt đầu, thực hiện, checkpoint

Luồng phụ thuộc cố định:
`setup → pattern:SLOT (theo plan) → arrangement → save → reopen → render → review`.

1. Read status, lấy revision/next_step. Begin đúng bước; giữ attempt_id vừa trả.
2. Thực hiện tools A–F với expected/token mới cho từng thao tác; UI vẫn quan sát
   đúng project, target và stopped/Record off. Không chạy một batch khi chưa biết
   kết quả bước ghi trước. Giới hạn reply MIDI khiến steps nên ghi từng cửa sổ16.
3. Checkpoint đúng revision/attempt, với `evidence.ui_observation`10..1000ký tự
   mô tả quan sát thực tế. Đây là lời xác nhận của operator, không phải bằng chứng
   machine identity. Không tự điền đã nghe/chạy UI khi chưa thực hiện.
4. Checkpoint lỗi giữ pending và ghi event lỗi với revision mới: đọc status trước
   khi tiếp tục. Tool error không phải khẳng định DAW chưa thay đổi.

Ví dụ begin (ghi vào file JSON đưa cho helper):

```json
{"workflow_id":"UUID_FROM_CREATE","expected_revision":1,"step_id":"setup"}
```

UUID/revision là placeholder, phải thay bằng kết quả hiện tại. Helper:
`Song-Assist.ps1 -Action begin -JsonFile FILE`. CLI tương đương `python -m
flstudio_mcp song ACTION --json-file FILE`. Với validate/create file là plan;
list là `{"start":0,"limit":8}`; status là `{"workflow_id":"..."}`; các action
khác có đúng các trường tên như tool. Không có arbitrary tool/API dispatch.

## Bằng chứng của từng bước

| Bước | Checkpoint kiểm tra |
|---|---|
| setup | Tempo/4-4/timebase, inventory tên/route/volume/pan/unmuted channel, tên/unmuted mixer |
| pattern:SLOT | Tên/non-default pattern; steps đọc từng window16; notes so chính xác với plan sau lượng tử hóa C3 |
| arrangement | Song mode, length trong1tick và duration trong50ms so plan; operator quan sát clips/thứ tự/track |
| save | Job copy mới sau begin, đã collect, hash ổn định, song đúng độ dài và changed_flag0 |
| reopen | Cùng copy job; observation chứa full copy path; tên pattern/channel/routing/mix đọc lại, project clean |
| render | Render job mới sau begin, liên kết đúng copy đã lưu, collector F có cả sáu checks đạt |
| review | Copy/WAV hash còn khớp; listening đánh giá riêng bởi operator |

Evidence có các trường tùy bước: `piano_snapshots` map role→ID, `project_job_id`,
`render_job_id`, `receipt_ids` và `listening`. Trường không áp dụng bị từ chối.
`receipt_ids` chỉ là tham chiếu operator cung cấp, chưa xác minh và không bảo đảm
undo bền qua restart/load. Các receipt DAW vẫn có quy tắc/cache riêng A–F.

Pattern có notes cần mở đúng Piano Roll và prepare read với label:
`WORKFLOW_UUID:ATTEMPT_UUID:PATTERN_SLOT:ROLE`, thay các phần bằng dữ liệu begin.
Theo luồng C3 read → append/edit → verify độc lập, truyền snapshot ID cuối vào
checkpoint. Label gắn attempt để loại nhầm snapshot cũ, nhưng bản thân Piano Roll
chưa có machine target ID. Snapshot/steps được kiểm tra tại thời điểm chụp;
checkpoint không phải phép đọc nguyên project nguyên tử và không đọc clip events.
Nếu đổi project/nội dung xen giữa, kiểm tra UI và đọc lại bằng chứng trước tiếp tục.

Review: `listening="not_assessed"` giữ `awaiting_listening`; `needs_review` giữ
`needs_review`; chỉ `passed` đưa workflow sang `completed`. Nguồn đánh giá là
`operator_attestation`, không phải nghe tự động. Không đo LUFS/true peak trong G1.
`target_machine_verified=false` vẫn giữ, kể cả khi các checkpoint đã verified.

## Phục hồi sau gián đoạn

Dùng list/status tìm workflow. Pending có nghĩa thao tác ngoài **có thể đã chạy**;
không begin lại hay gửi lại setter từ journal. Recover observe ghi state mới và
trả retry_permitted=false. Sau đó đọc đúng score/steps/parameter hoặc collect job
đã có để checkpoint; state transport một mình không xác định kết quả note write.
Nếu chưa đủ bằng chứng, giữ pending và kiểm tra thủ công. Abandon chỉ đóng journal,
giữ pending/history/artifact và không tự rollback. Workflow completed/abandoned
không nhận chuyển trạng thái mới. Journal được giữ trên đĩa, receipt native vẫn
có thể mất khi load; dùng bản sao đã lưu để phục hồi nội dung khi cần.

Artifacts vẫn có TTL3600s cho prepare/collect của F: hoàn tất save/reopen/render
trong hạn. Review kiểm tra lại file theo hash đã lưu, không cần job F còn TTL.
Thư mục journal từ `FL_MCP_SONG_ROOT`; installer mặc định `.local\songs` trong
repo và giữ env cũ khi nâng cấp. CLI config mặc định dùng
`%LOCALAPPDATA%\FLStudioMCPPhaseA\songs` nếu chưa đặt env.

## Kiểm thử và kết quả demo

```powershell
.\.venv\Scripts\python.exe scripts\Smoke-Song.py --plan .local\demo-plan.json --output .local\song-smoke.json
.\scripts\Test.ps1
```

Smoke tạo journal thử, begin setup, restart MCP subprocess, tìm lại/list/status,
observe rồi abandon. Không ghi DAW, không cần tự khai đã quan sát hay nghe.
Unit tests dùng dữ liệu giả có ghi rõ, bao gồm full pipeline/review; không dùng
FLP byte mẫu trong test làm bằng chứng runtime. Demo FL thật16bars/120BPM đã qua
setup/composition/arrangement/save/reopen/render, WAV32s/stereo44100/16-bit đạt
PCM. Người dùng đã trả lời “Nghe đạt yêu cầu demo”; review được ghi riêng và
workflow demo completed ở revision23. Evidence: [VALIDATION.md](VALIDATION.md).
