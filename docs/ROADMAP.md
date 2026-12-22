# Các giai đoạn và tiêu chí kết thúc

## A — Kết nối, trạng thái và transport/tempo

- [x] Đối chiếu repo REA và các server FL công khai; ghi nguồn API.
- [x] Code server MCP stdio và controller SysEx có capability negotiation.
- [x] Validation, timeout, correlation ID, duplicate suppression, logging và process lock.
- [x] Installer có backup, gỡ cài bảo toàn tệp khác, cấu hình client và scripts.
- [x] Tests controller, MIDI client, installer và MCP stdio.
- [x] FL host tải controller thành công; handshake trả API 45.
- [x] Read state đối chiếu UI trên FL Studio 26.1.7.5654.
- [x] Play/stop, tempo 140 → 140.125 → 140 BPM trên project thử nghiệm.

Đã nghiệm thu các thao tác cơ bản của A trên project `MCPtest.flp`; kết quả trong
`VALIDATION.md`. Đã sửa lỗi đơn vị tempo phát hiện khi chạy thật.

## B — Mở rộng quan sát sau khi A qua nghiệm thu

- [x] Ba tools đọc channel/mixer/pattern, capability riêng và validation.
- [x] Phân trang theo dung lượng MIDI, không cắt tên, ghi rõ quy ước index.
- [x] Mixer tự đếm insert mới; loại utility track khỏi range truy cập.
- [x] Tests cho index, Unicode, frame budget, empty bank và tăng số mixer insert.
- [x] Live smoke: 1 channel, 16 insert + Master, bank 0 pattern nhưng slot hiện tại 1.
- [x] Fixture 3 channel; bộ lọc B Lead/Unsorted và pattern có step ở slot 1/3/7.
- [x] Đối chiếu runtime sau khi thêm insert bằng nút +: 16 → 17, cộng Master thành 18 mục.
- [x] Sửa lỗi pattern cách quãng, manifest đối chiếu runtime và tests hồi quy.

Bản 0.2.1 đã qua nghiệm thu B cơ bản trên host API 45. Chưa thử project lớn hoặc
host khác. Không hứa đọc mọi trạng thái plugin/toàn bộ project; không thêm thao tác
ghi mixer/channel trong B.

## C1 — Volume, pan, mute có kiểm soát

- [x] Sáu tools channel/mixer với schema số/boolean chặt chẽ, kiểm tra index runtime.
- [x] Đối chiếu tên/giá trị expected; safeToEdit + stopped + Record off.
- [x] Đọc lại ngay hoặc chờ OnIdle có deadline, không gửi lại setter.
- [x] Khôi phục một thuộc tính theo receipt; từ chối thay đổi xen giữa và xóa receipt khi load.
- [x] Unit/MCP tests cho guards, duplicate, deferred callback, expiry, cache và cleanup.
- [x] FL API 45: đủ sáu thao tác trên channel 2/insert 17; khôi phục và manifest khớp.
- [x] Khảo sát native undo: probe chưa khôi phục volume, không bật capability native undo.

C1 hoàn thành trong bản 0.3.0 trên host đã xác minh; bản 0.5.0 đã thử bổ sung cả
volume/pan/mute và restore trên Master thật. Chưa xác minh native undo cho mọi
thuộc tính, host khác hoặc project đang automation.

## C2 — Pilot Piano Roll có bước chạy trong FL (0.4.0)

- [x] Đối chiếu manual/reference cài tại máy; probe hai runtime độc lập.
- [x] Xác minh `flpianoroll` không có trong MIDI; MIDI modules không có trong Piano Roll.
- [x] C2 giữ dialog mode khi probe ghi ngoài thư mục script thất bại; C3 kiểm tra lại phạm vi này.
- [x] Sáu tools assisted UI: status, prepare read/append/restore, accept và cancel.
- [x] Schema chặt chẽ, UUID, 300 giây, process lock, manifest/hash và bảo toàn script khác.
- [x] Guard snapshot/timing, checkbox mặc định tắt, phân biệt prepared với executed.
- [x] Snapshot đủ 16 thuộc tính; tối đa 8 nốt; append và restore không clear score.
- [x] Sửa lượng tử hoá cutoff/resonance và velocity/pan phát hiện khi đọc độc lập trên FL thật.
- [x] Fixture riêng: 0 → 1 → 2 → 1 → 0 nốt, đọc độc lập cuối khớp; tests hồi quy.

Nghiệm thu **pilot assisted UI** trên host API 45; không tuyên bố kết nối Piano Roll
tự động. Chi tiết: [PIANO_ROLL.md](PIANO_ROLL.md). Chưa có project/channel ID và guard
transport trong Piano Roll runtime; phải đối chiếu cửa sổ và stopped/Record off.

## C3 — Editing nốt và kết quả trực tiếp (0.5.0)

- [x] Probe đọc/ghi thành công tệp tạo sẵn trong thư mục Piano roll scripts; sửa kết luận quá rộng từ probe C2.
- [x] File result mode, handshake trước ghi, nonce/claim chặn replay, xử lý incomplete/unknown và dialog fallback.
- [x] Thêm edit/delete; restore theo kế hoạch ngược, giữ thuộc tính nốt không đổi và số bản trùng.
- [x] Receipt chỉ cấp sau lượt đọc độc lập sau commit, cả hai mode.
- [x] Giới hạn 512 nốt trong file mode; schema, installer/config/CLI/logging và tests.
- [x] MCP stdio thật: 0 → 64 → sửa hai nốt → xoá còn 61 → restore 64 → restore sửa → restore 0.
- [x] FL thật: không tick không ghi, replay bị bỏ qua, snapshot cũ bị từ chối; đọc cuối khớp baseline.
- [x] 230 tests đạt, lint/pip check sạch; Master C1 ghi và khôi phục đã qua.

**Giai đoạn C hoàn thành trong phạm vi C1/C2/C3 đã mô tả trên host này.** Piano Roll
vẫn cần UI chạy script, kiểm tra đúng target và stopped/Record off. 512 nốt chỉ
unit-tested; live 64. Không có native undo, trigger tự động hay runtime target ID.
Chi tiết nghiệm thu và phần chưa thử: [VALIDATION.md](VALIDATION.md).

## D — Workflow pattern, steps và routing (0.6.0)

- [x] Đối chiếu public MIDI API; capability gates, schema và guard tokens.
- [x] 14 tools mới: metadata, solo, channel/mixer sends, steps, select/create/clone, open Piano.
- [x] Đọc lại OnIdle, receipt restore, chặn feedback cycle; không retry ghi.
- [x] Live đổi/restore tên và màu 3 scope, solo channel/insert, channel routing,
  mixer send và 3 step windows; empty slot create/restore.
- [x] Demo pattern 3 channel bằng steps + C3 notes; native clone và đọc độc lập từng channel.
- [x] Installer nhúng runtime thành file độc lập, CLI/PowerShell helper, smoke scripts,
  unit/MCP tests và tài liệu giới hạn.

D giới hạn trên host đã thử; clone không tự xác minh toàn bộ event hay có undo xoá
pattern, Piano vẫn cần UI chạy script. Xem [WORKFLOW.md](WORKFLOW.md).

## E — Plugin và âm thanh thực (0.7.0)

- [x] Đối chiếu public API và chạy thật trên 3x Osc/Fruity Balance.
- [x] Sáu tools metadata/parameter/read-write/editor/mixer peaks; tổng43tools.
- [x] Token guard, stopped/Record off, OnIdle read-back, receipt restore, không retry ghi.
- [x] Phân trang1024 bytes; plugin capabilities tách reply để giữ các thao tác A–D.
- [x] Nạp plugin/preset/sample qua UI có đối chiếu; không công bố load API chưa xác minh.
- [x] Demo kick/bass/piano, meter riêng từng nguồn; effect gain .8→0→.8 và tín hiệu phục hồi.
- [x] Tests, MCP smoke thật, installer nhúng runtime, CLI/helper và tài liệu.

E là pilot trên host API45 và hai plugin đã thử. Sampler có âm nhưng không truy cập
parameter qua plugins API; metadata không phải stable instance ID. Chưa xác minh
mọi VST, automation, native undo, preset tự động hoặc audio capture/render.
Xem [PLUGINS.md](PLUGINS.md), [VALIDATION.md](VALIDATION.md).

## F — Arrangement và đầu ra có bước UI (0.8.0)

- [x] Đối chiếu public playlist/song/project API, probe đơn vị và capability thật.
- [x] Bốn tools MIDI đọc arrangement/Playlist metadata, mode/seek guard/read-back/restore.
- [x] Bốn tools prepare/collect cho Save As và WAV; UUID paths, TTL, lock, hash, không overwrite.
- [x] Đo WAV integer PCM: format/duration/peak/RMS/full-scale/silence, trả tiêu chí riêng.
- [x] Live MCP: quét metadata1..128, đổi mode/no-op/conflict/restore, seek96ticks/restore,
  playing guard; E plugin smoke hồi quy trên controller cuối.
- [x] UI đặt pattern9 thành9bars, Save As, mở lại đúng copy, export Full song/Cut remainder.
- [x] WAV thật stereo44,1kHz/16-bit/15,428571s; cả sáu tiêu chí PCM đạt.
- [x] 319 tests đạt/1 symlink skip; lint/pip check, installer/config/CLI/helpers/tài liệu.

F nghiệm thu pilot trên host này. Playlist chỉ metadata trong cận quét128,
không công bố clip CRUD hoặc tổng track. Đặt clip/lưu/export còn cần UI; không
có path/identity API đã xác minh. Chưa nghe đánh giá, đo LUFS/true peak, xác minh
import audio hay render tail/selection khác. Các phần này là công việc tiếp nối,
không được đánh dấu thành API tự động. Xem [ARRANGEMENT.md](ARRANGEMENT.md).

## G — Workflow soạn nhạc và mix

### G1 — Plan và journal / server0.9.0

- [x] Plan4/4,16–32bars, bindings voice/pattern/notes/steps và bố cục nhiều đoạn.
- [x] Journal atomic/lock/revision/checksum/history, begin trước external work,
  checkpoint native/owned evidence, list/status/recover qua restart, không retry DAW.
- [x] Bảy tools mới, CLI/helper/config, builder demo và smoke restart thực.
- [x] Demo16bars/120BPM,3nguồn âm, piano gồm hợp âm và melody,4pattern khác nhau.
- [x] Đọc độc lập C3 từng score, steps cửa sổ16, bố trí clip qua UI.
- [x] Save As, mở lại source copy, WAV32s/stereo44,1kHz/16-bit đạt PCM.
- [x] Hồi quy A/B/C1/D/E/F liên quan; unit/MCP tests và tài liệu.
- [x] Người dùng nghe và đánh giá đạt yêu cầu demo; review passed, journal completed/revision23.

G1 triển khai orchestration có giám sát, chưa tự đặt clips/chạy UI hoặc máy chứng
minh project identity. Checkpoint tham chiếu evidence có giới hạn, receipt native
vẫn volatile. Xem [SONG_WORKFLOW.md](SONG_WORKFLOW.md).

### G2 — Đo audio và render giữ đuôi / server0.10.0

- [x] Hai tools capabilities/analysis, tổng60; LUFS/true peak/LRA qua FFmpeg đã probe.
- [x] Hash/source/engine binding, archive collected jobs, báo cáo riêng, không normalize.
- [x] Fixtures mono/stereo/gain/silence/intersample; giới hạn timeout/log/input.
- [x] Cut/Leave remainder, defaults và manifests F/G1 tương thích.
- [x] Bản sao G2 được Save As/mở lại; WAV Cut32s và Leave36,526s đạt PCM và đo audio.
- [x] CLI/helper/installer/config, smoke MCP thật và regression/tests/tài liệu.

G2 là pilot phép đo và hai profile whole-song. Demo G1 đã nghe đạt, chưa có yêu cầu
đổi mix nên không tăng gain/limiter chỉ để đạt một LUFS tùy chọn. Leave mới chưa
được người dùng nghe duyệt riêng. Xem [AUDIO_QUALITY.md](AUDIO_QUALITY.md).

### G3 — Render selection/loop và ma trận tương thích / server0.11.0

- [x] Tool prepare selection, tổng61; snapshot/token guard, duration operator đối chiếu UI.
- [x] Whole-song/selection cut/leave/wrap; schema/CLI/helper giữ defaults F/G1/G2.
- [x] Save As/mở lại nguồn selection; raw PPQ96 đối chiếu vùng16bars và4bars.
- [x] Export/collect WAV thật, PCM16/24-bit, LUFS/true peak qua engine đã xác minh.
- [x] Probe plugin read-only, phân trang/cận ref/parameters, metadata drift và raw values.
- [x] Song journal từ chối selection ở bước render cả bài; tests/regression/tài liệu.
- [x] Ngày24/10/2026, người dùng xác nhận đã nghe và đánh giá đạt loop Wrap8s/24-bit,
  render job `de511af9c8584f3a8ce5f3928681e7ac`; biên nhận riêng gắn SHA256 của WAV.

G3 vẫn giữ raw units, không tự đổi duration qua BPM. Nhận xét nghe là nghiệm thu
của người dùng cho đúng loop trên, không phải chứng nhận tự động cho mọi render.
Không đổi mix/chuẩn loudness khi chưa có yêu cầu cụ thể. Chỉ một host/stock plugins
đã thử, không suy sang VST bất kỳ. Xem [RENDER_PROFILES.md](RENDER_PROFILES.md).

### G4 — Mở rộng tương thích và chốt phạm vi1.0

**Pilot G4/server0.12.0 hoàn tất trên host đã thử ngày24/10/2026.**

- [x] Serum2.1.5/Supermassive5.0 VST3: đọc bank, thử Main Vol/Mix có read-back/restore.
- [x] Probe bounded theo khoảng; report không suy inventory đầy đủ/khả năng ghi.
- [x] Save As/mở lại PPQ192, whole-song WAV32s và tempo ramp WAV27.617800s.
- [x] Selection bars5–9/raw3072..6144 dưới ramp, WAV7.114444s; expectation đặt trước.
- [x]417tests đạt/1skip, ma trận hỗ trợ/giới hạn và bộ fixture hướng tới1.0.

Chi tiết và các mục chưa xác minh: [COMPATIBILITY.md](COMPATIBILITY.md).
Phạm vi đã chốt theo các tiêu chí dưới đây:

- Loop G3 đã được nghe duyệt; các bản Leave/whole-song khác cần nhận xét riêng nếu
  được dùng làm đầu ra nghiệm thu. Chỉ chọn loudness đích/chỉnh mix khi có yêu cầu.
- Chọn một nhóm plugin bên thứ ba và project đại diện; kiểm thử đọc, ghi/restore
  khi được hỗ trợ, save/reopen và render, có report riêng theo plugin/host/version.
- Thử PPQ khác và tempo map trên project riêng. Giữ duration operator/UI nếu chưa
  có cách tính đã xác minh. Float WAV là mở rộng tùy nhu cầu, không chặn1.0 PCM16/24.
- Chỉ thêm automation khi public API và hành vi thực tế đã được kiểm chứng. Chạy
  bộ conformance chuẩn trước mọi tuyên bố tuân thủ EBU; không bắt buộc cho1.0.
- **Đầu ra:** ma trận hỗ trợ/giới hạn và bộ project nghiệm thu được chốt cho1.0;
  mọi trường hợp thử có bằng chứng hoặc được ghi rõ chưa hỗ trợ.

### R — REA hỗ trợ nghiên cứu, tùy chọn từ G4

Đây là nhánh bổ trợ được đề xuất ngày24/10/2026, chưa cài hoặc chạy REA trên
dự án. Nó không phải dependency runtime và không phải điều kiện bắt buộc cho1.0.

- Chỉ mở một cuộc điều tra khi có câu hỏi cụ thể mà docs/public API/probe thông
  thường chưa giải quyết, ví dụ khác biệt giữa hai bản plugin trong ma trận G4.
- Trước tiên xác minh REA/provider hoạt động trên Windows bằng binary/fixture
  tự tạo, mã mở hoặc thành phần có quyền phân tích; pin version và ghi nguồn/hash.
- Với FL Studio hoặc plugin thương mại, xác minh phạm vi được phép trước mọi
  phân tích binary/runtime. Giữ ràng buộc ban đầu: không reverse engineer trái
  điều khoản, không suy quyền phân tích chỉ từ việc đang có bản cài.
- Kết quả phải có câu hỏi, bằng chứng, hạn chế và test tái lập. Chỉ đưa một cách
  tích hợp vào sản phẩm khi interface/quyền sử dụng và hành vi đã được xác minh;
  nếu không, ghi giới hạn và tiếp tục workflow UI có giám sát.
- **Đầu ra:** báo cáo điều tra + test/giới hạn cụ thể. Không hứa REA tạo được API
  Playlist, preset hoặc render mà FL chưa cung cấp công khai.

Nguồn và giới hạn REA: [RESEARCH.md](RESEARCH.md). Dùng REA sớm nhất ở G4 khi
phát sinh vấn đề phù hợp; có thể dùng lại trong H1 để điều tra lỗi đã tái lập.

## H — Đóng gói và ổn định phát hành

### H1 — Độ bền và phục hồi

**Đã triển khai server0.13.0; nghiệm thu có giới hạn theo biên bản H1.**

- [x] Chẩn đoán local khi FL offline; reconnect đọc capabilities/state, không replay.
- [x] Timeout/driver I/O nhả handles/lease; không gửi write đã quá deadline lúc mở.
- [x] FL thật: mất reply có chủ đích, đọc độc lập/restore có guard, duplicate cache,
  hai process và chủ lease bị kill. Driver loss là fault injection, không unplug.
- [x] Project reload và một lần FL restart; token/receipt cũ bị chặn. Sửa routing
  output Requests/Responses trùng102 đã phát hiện khi restart.
- [x] MCP process crash sau begin: pending/revision/checksum giữ; status đọc offline,
  recover chỉ observe khi host trở lại; flush/fsync/replace lỗi giữ canonical.
- [x] 64 pattern mới/16step mỗi pattern trên project4channel, PPQ192; lưu copy riêng.
- [x] Mở lại copy tải, đọc độc lập đủ64 pattern/1.024step; switch về bản nền9pattern,
  token cũ bị chặn. Reconnect sau restart người dùng đạt sau khi sửa lại routing.
- [x] H2 xác minh quy trình có người thao tác: disconnect trước thoát, output101/102
  giữ qua hai lượt restart không remap. Nguyên nhân nội bộ của lỗi H1 chưa xác định;
  chưa nghiệm thu restart unattended.
- [ ] Unplug phần cứng/driver khác, project nhiều VST, mất điện/network filesystem:
  chưa nghiệm thu, không thuộc bằng chứng H1 trên cấu hình hiện tại.

Hướng dẫn xử lý, giới hạn độ bền, probe tái lập và trạng thái kiểm tra:
[RELIABILITY.md](RELIABILITY.md), [VALIDATION.md](VALIDATION.md).

### H2 — Cài đặt và vận hành trên Windows

**Server0.14.0; nghiệm thu trên host Windows hiện tại và profile thử tách biệt.**

- [x] Tái lập `---` trở về102; explicit Requests output101/Responses102 giữ qua
  hai lượt restart thủ công; cùng MCP PID reconnect. Chưa kết luận root cause.
- [x] `fl_disconnect` nhả chính cổng/lease, không ghi DAW/replay; tổng64tools.
- [x] Cài offline, package rollback0.13, nâng0.13→0.14 và gỡ trên profile riêng;
  Windows PowerShell5.1, đường dẫn khoảng trắng/tiếng Việt, giữ file khác/dữ liệu.
- [x] Doctor/runtime, logs theo PID, config merge/no-op/backup/guarded rollback;
  Piano reinstall giữ handshake/state và gỡ từ chối pending job/file đã sửa.
- [x] Bundle Python3.10/Windows x64 gồm44wheel exact/hash, verifier trước pip;
  tests474passed/1skip, tài liệu ma trận và kiểm tra bảo toàn dữ liệu cũ.
- [ ] Windows VM sạch và Python3.11/3.12 live: chưa nghiệm thu, ghi rõ ngoài bằng
  chứng H2; không coi profile tách biệt là một OS sạch.

**Đầu ra:** gói offline, report install/upgrade/uninstall/rollback và quy trình
[WINDOWS_SETUP.md](WINDOWS_SETUP.md), biên bản trong [VALIDATION.md](VALIDATION.md).

### H3 — Release candidate và1.0

**Hoàn tất nghiệm thu RC, promote1.0.0 trong phạm vi công bố ngày26/10/2026.**

- [x] Chốt64tools bằng schemas/annotations snapshot và regression test; controller
  0.8.0/protocol1 giữ nguyên. Changelog và acceptance gate offline có SHA bindings.
- [x] RC PPQ192: pan/steps/seek có guard/read/restore; Serum Main Vol và Supermassive
  Mix roundtrip; Piano append/edit/restore với read độc lập, lưu/mở lại score khớp.
- [x] Playlist drag có quan sát và đưa lại vị trí cũ; Save As copy mới, reopen,
  Full song/Cut/PCM24-bit27.617800s; đo LUFS/true peak, không tự chuẩn hóa mix.
- [x] Journal pending giữ qua process restart, recover chỉ observe rồi abandon;
  regression485passed/1skip, không replay DAW writes.
- [x] Stock/PPQ96: 3x Osc Osc1panning và Fruity Balance Volume roundtrip/restore,
  pan/steps/seek và reconnect trên copy tách biệt; không save đè nguồn G1.
- [x] Gói offline RC upgrade/uninstall profile riêng, bảo toàn và biên bản cuối.
- [x] Người dùng nghe đạt đúng WAV H3/job/SHA; lời duyệt G1/G3 không dùng lại.
- [x] Gate RC đạt; promote1.0.0, build/kiểm tra package bản cuối và chốt giới hạn.

**Đầu ra:** release1.0 sau khi nghiệm thu đầu-cuối đạt trong phạm vi công bố;
trạng thái candidate hiện hành ở [RELEASE_CANDIDATE.md](RELEASE_CANDIDATE.md).

Đích1.0 là MCP workflow có giám sát chạy ổn định trên cấu hình đã hỗ trợ. Piano
Roll chạy script, đặt clip, nạp plugin/preset, Save As và export vẫn có bước UI
cho đến khi có interface phù hợp được xác minh. Tự động hóa toàn bộ FL, mọi VST
và mọi host không phải tiêu chí hoàn thành1.0.

## I — Sau bản1.0

### I1 — Bản1.0.1: vận hành và nghiên cứu cầu nối qua file

**Đã triển khai experiment và nghiệm thu phạm vi local ngày26/10/2026.**
Kết luận: giữ MIDI mặc định; prototype file chưa loại bỏ activation/mapping
và latency cao hơn trên host này. [FILE_BRIDGE.md](FILE_BRIDGE.md) có raw evidence,
các lượt lỗi/chưa đo và hướng dẫn cài riêng. Không nghiệm thu file thay toàn bộ1.0.

- [x] Pin Goldwep commit/license và đối chiếu public callbacks; không sao chép code
  hoặc mặc định kết quả FL2024 áp dụng FL2026. Không dùng REA/private API.
- [x] OnInit/OnIdle/API45, input enabled và các output assignments được probe thật.
  Cả hai outputs`---` khiến ticks0; chưa bỏ được MIDI activation/loopMIDI.
- [x] Embedded Python/Unicode: bytes binary roundtrip/fsync đạt; str binary,
  rename/delete báo SystemError. Host dùng mailbox cố định, bounded polling.
- [x] Session/request ID, deadline/owner lease, strict size/schema, duplicate cache,
  durable pending và unknown outcome chặn ghi tiếp, không retry/fallback.
- [x] Read-only trước pan guarded/independent read/restore; lost reply, client
  crash thật, FL restart cùng MCP và project load. Duplicate/partial/stale/disk
  failure có unit tests; phân biệt rõ với live evidence.
- [x] Đối chứng idle/playback MIDI–file; modal save-changes chỉ file, MIDI modal
  chưa đo. Source/path identity vẫn cần operator. Không kết luận từ số64tools.
- [x] Installer/config/gỡ riêng có ownership/backup, read-only mặc định; docs và
  CI matrix Windows3.10/3.11/3.12. Local regression và offline package verification.
- [x] Quyết định go cho experiment/no-go thay mặc định; trả FL về Phase A/101–102,
  tắt host write gate của bản thử và giữ config/data hiện có.
- [ ] Windows VM sạch/máy thứ hai, Python3.11/3.12 live và CI remote: chưa chạy.
  Profile thử cùng OS không thay thế các gate này.

### I2 — Mở rộng nghiệm thu vận hành

**Máy thứ hai/Windows sạch tạm chờ theo yêu cầu người dùng ngày13/11/2026.**
Không chặn I3. Python3.12 đã chạy unit/stdio/live UI trên host I3; chưa thay thế
nghiệm thu mọi workflow trên môi trường khác.

- Cài/nâng/rollback/gỡ từ bundle trên Windows sạch hoặc máy thứ hai, thu report
  thay vì coi CI unit tests là nghiệm thu DAW.
- Đo lại callback activation/restart với driver khác, một cáp/port riêng và modal
  đối chứng. Chỉ mở rộng file writes/workflow sau khi chứng minh lợi ích cấu hình.
- Giữ MIDI và assisted UI workflow hiện hành; chưa lên lịch dùng REA vì chưa có
  câu hỏi cần binary analysis và phạm vi cho phép được xác minh.

### I3 — Backend UI tùy chọn / 1.1.0

**Đã triển khai và nghiệm thu local ngày13/11/2026.**

- [x] Probe agent-desktop1.2.0: main/menu/render settings/plugin selector không có
  semantic refs thực dụng; Windows Save As/Open/WAV filename có controls đã xác minh.
- [x] Native runner SHA/version pin, bounded subprocess/no shell, evidence local.
- [x] Owned artifact stage/read-back/submit, process generation/window/type/value/job
  guards, không overwrite; journal durable và review không replay.
- [x] Optional5MCPtools/CLI/script/doctor; giữ default64tool schemas/controller MIDI.
- [x] Save As/collect/reopen thật, hash copy giữ; WAV filename handoff rồi render qua
  UI, collect27.6178s/6PCMchecks đạt. Không tự nhận render settings đã machine verified.
- [x] Real MCP crash sau filename set: intent giữ qua process restart, resubmit chặn;
  explicit review và Cancel. Unit tests thêm submit-crash/conflicts/intent failure.
- [x] Sửa runtime3.10 mất sang3.12.16, config Piano state root có backup, giữ dữ liệu.
- [x] Regression543pass/1skip, optional MCP69tools thật, package/profile/evidence riêng.
- [ ] UIA render settings/plugin selector, locale/host khác: chưa hỗ trợ/chưa xác minh;
  giữ assisted UI. Không cần REA cho phạm vi I3.

Hướng dẫn/kết quả: [DESKTOP_BACKEND.md](DESKTOP_BACKEND.md).

### I4 — Điều phối workflow nhiều bước / 1.2.0

- [x] Nối Save As, reopen và WAV bằng checkpoint, revision và journal I3.
- [x] Dùng I3 cho file dialog và kiểm tra trực quan ở render settings.
- [x] Thử đầu cuối trên bản sao riêng và phục hồi sau khi MCP thoát giữa hai journal.

[Hướng dẫn và phạm vi I4](DELIVERY_WORKFLOW.md)

### I5 — Tìm plugin trong thư viện / 1.3.0

- [x] Tool chỉ đọc cho danh mục Generator, Effect và Installed trong thư mục FL.
- [x] Giữ preset theo đường dẫn và ghi nguồn thông tin hãng, format, category.

[Hướng dẫn I5](PLUGIN_CATALOG.md)

### I6 — Nạp preset có xác minh / 1.4.0

- [x] Chọn preset I5 và ghi đích trong bản sao project.
- [x] Nạp Serum 2 vào channel mới và ValhallaSupermassive vào slot trống qua UI.
- [x] Đọc lại hai vị trí và giữ kết quả chưa rõ qua journal.

[Hướng dẫn I6](PRESET_LOAD.md)
