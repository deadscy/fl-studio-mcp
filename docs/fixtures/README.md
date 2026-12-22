# Fixture nghiệm thu B

File FLP trên máy: `C:\Projects\fl-studio-mcp\.local\fixtures\phase-b-validation.flp`.
Được Save As từ project thử trước khi thêm dữ liệu; project gốc không bị lưu đè.
Binary FLP là artifact local, không cần đưa vào source control.

Manifest `phase-b-expected.json` là tập giá trị mong đợi độc lập với kết quả MCP.
Kiểm tra tên Unicode, volume/pan/mute, routing, tổng số mục và toàn bộ slot index.

## Dữ liệu và cách tái tạo

1. Trên bản sao project trống, Clone Sampler hai lần trong Channel Rack.
2. Đặt tên và thuộc tính ba channel theo manifest; đưa channel index 2 vào group
   `B Lead`. Hai channel đầu nằm trong `Unsorted`. Chuyển bộ lọc giữa hai group
   phải cho cùng inventory toàn cục 0/1/2 qua MCP.
3. Dùng nút **+** ở cuối mixer có 16 insert để tạo insert 17. Đổi tên, pan,
   volume và mute insert này theo manifest. Tổng inventory = Master + 17 insert.
4. Tạo pattern slot 1 `B Nhịp`, slot 3 `B Giai điệu`, slot 7 `B Kết`. Bật lần lượt
   step offset 0 trên channel 0, offset 4 trên channel 1, offset 8 trên channel 2.
   Giữ các slot 2/4/5/6 mặc định. Chọn pattern 7 trước khi kiểm tra manifest.
5. Lưu fixture riêng. Giữ 140 BPM, stopped và Record tắt.

Trong lượt nghiệm thu, các thuộc tính/step được thiết lập qua API chính thức
`channels.setChannelName/setChannelVolume/setChannelPan/muteChannel/setTargetFxTrack`,
`mixer.setTrackName/setTrackVolume/setTrackPan/muteTrack`,
`patterns.jumpToPattern/setPatternName` và `channels.setGridBit`. Sau đó
`getGridBit` trả 1 ở cả ba vị trí đã tạo. Các API này chỉ dùng để chuẩn bị fixture,
không được công bố thành tool ghi trong bản B.

Sampler không nạp sample âm thanh. Fixture kiểm tra dữ liệu/quan sát, không xác nhận
chất lượng âm thanh hoặc khả năng phát tiếng của plugin.

## Chạy lại

Mở fixture trong FL với controller 0.2.1/API 45 và loopMIDI đang chạy. Tại repo:

```powershell
$env:FL_MCP_REQUEST_PORT = 'FL MCP Requests 2'
$env:FL_MCP_RESPONSE_PORT = 'FL MCP Responses 2'
.\.venv\Scripts\python.exe scripts\Smoke-Live.py --limit 1 --expect docs\fixtures\phase-b-expected.json
.\.venv\Scripts\python.exe scripts\Smoke-Live.py --expect docs\fixtures\phase-b-expected.json
```

Tên cổng trên là cấu hình đã xác minh trên máy này; máy khác dùng `ports` để lấy tên.
Hai lệnh chỉ đọc, kiểm tra lần lượt cursor từng mục và trang tự co theo frame budget.
Chúng cần `fixture_verified=true`, không chỉ đủ số lượng hàng. Nếu thay đổi fixture,
manifest phải được cập nhật có chủ đích, không sinh tự động từ inventory đang kiểm tra.

## Các bản sao C

C1: `.local/fixtures/phase-c-validation.flp`; C2: `phase-c2-validation.flp`;
C3: `phase-c3-validation.flp`. Mỗi bản được Save As riêng trước khi thử, không lưu
đè B hoặc project gốc. MIDI controller hiện tại 0.3.0. Giữ current pattern 7
`B Kết`, Piano Roll channel 0 `B Kick - Nhịp`, 140 BPM, stopped và Record off.
Piano Roll baseline của target này là 0 nốt; các pattern/channel khác giữ fixture B.

Để tái tạo lượt C3 trên bản sao trống, dùng [luồng Piano Roll](../PIANO_ROLL.md):
read/collect, append 64 nốt, verify, edit, verify, delete, verify rồi restore các
receipt theo thứ tự ngược. Phải chạy script UI riêng ở mỗi bước execute/verify.
Không dùng snapshot/receipt ID của lượt nghiệm thu cũ làm đầu vào mới.

Fixture 64 nốt của lượt nghiệm thu: với i=0..63, pitch=60+i%12, time=i*96,
length=72, velocity=.8 nếu i lẻ/.63 nếu chẵn, pan=.37 nếu lẻ/.75 nếu chẵn,
color=i%4, muted=(i%11==0); thay nốt thứ hai bằng bản sao nốt đầu để có bản trùng.
Sửa ordinal snapshot 0 thành pitch42/time7000/length180/velocity.63/pan.21/color7/
mutedtrue và ordinal63 thành pitch84/time8000. Sau read mới, xoá ordinal 0/5/20.
Khôi phục delete → edit → append, read cuối phải bằng baseline 0 nốt.

Live đã xác minh 64 nốt, PPQ96/4-4 trên host này. Giới hạn 512 và các thuộc tính
phức tạp khác có unit tests, chưa nghiệm thu live. Sampler không nạp sample;
fixture không kiểm tra âm thanh. Evidence cục bộ tại `.local/c3-live/*.json`,
`.local/phase-c3-evidence.json` và `.local/phase-c3-master-smoke.json`.

## Fixture và output F (0.8.0)

`.local/fixtures/phase-f-validation.flp` là bản sao E demo có cùng hash
`a843ffa826e8b9bfc2eecd044a07cd05d4d8ae6027a3029f45709d0774bcac48`.
Không lưu đè file này khi arrange. Trong UI chọn clip **E Audio Demo** ở dropdown
Playlist (current pattern của API có thể khác clip source), đặt9clips một bar
trên Track1,140BPM,Song mode. Tạo job Save As mới, lưu/mở lại bản sao; tạo render
job mới rồi Full song/Cut remainder/WAV16/stereo44100, collect và kiểm tra.

Output nghiệm thu nằm trong `.local/artifacts/`: project job
`ae8fdbd3d85e4ea4b714131cb129d1f8`, render job
`56f1f0add81c4deaa6256407486cb237`. Đây là artifact local, IDs chỉ tham chiếu
evidence, không dùng để chạy lại sau TTL3600s. WAV dài15,428571s,680400frames;
hash/levels/giới hạn xác minh ở [../VALIDATION.md](../VALIDATION.md).
Quy trình tạo jobs mới: [../ARRANGEMENT.md](../ARRANGEMENT.md).

## Demo G1 (server0.9.0)

`.local/fixtures/phase-g-validation.flp` là copy E demo cùng hash, Playlist ban
đầu trống. Sinh plan bằng `scripts/Build-G1-DemoPlan.py`, dùng luồng
[../SONG_WORKFLOW.md](../SONG_WORKFLOW.md) tạo4pattern mới10..13, mỗi pattern4bars.
Ba channel âm thanh giữ instrument E; piano chứa cả hợp âm và melody. Đặt clips
vào bars1/5/9/13 qua UI. Save As mới vào project job
`0d6ab7a0c7db4a808bd2f1607580b03c`, reopen, WAV job
`6af6d9ad2eae4daeb2433a8cdcd61f66`,32s/120BPM. Không ghi đè G validation.

Các IDs trên là evidence, không dùng để prepare/collect lại sau TTL. Workflow
`243350a064ff4693b85e2ed0ffaa3d74` giữ journal qua restart; người dùng đã nghe đạt,
review passed và completed/revision23. Không suy ra completed chỉ từ numeric checks.
Hash/counts và regression xem
[../VALIDATION.md](../VALIDATION.md).

## G2 — Audio measurement/tail profiles

G2 Save As/mở lại G1 demo vào source job `d776551731bd43be8af05424da8b0c53`;
không ghi vào G1 fixture/source. Render Cut job `61ba690c1950428b8d77a5a0390e6a1d`
và Leave job `4d86c65486c44f5285c5fc3beff00dc9`, PCM16/stereo44100,32s/36,526s.
Các IDs là evidence local, không tái prepare/collect sau TTL. Analysis đọc lại
archive collected sau khi kiểm tra hash, gồm cả WAV G1, không sửa manifest cũ.
Tín hiệu tổng hợp riêng ở `.local/g2-live/reference/`, không phải fixture FLP
hoặc bài nhạc được nghe duyệt. Quy trình và giới hạn:
[../AUDIO_QUALITY.md](../AUDIO_QUALITY.md).

## G3 — Render scopes và probe

Source toàn bài job `653910a6e0244cd58a30de1651402ea0`; source có selection
bars5–9 job `f52fb8805e5e46779a2f5f0cbbaf7a91`, đều Save As mới và mở lại qua UI.
Không ghi đè source/fixture G1/G2. Selection Cut `e24c9388853f42d5851cb3cc530e3f92`
và Wrap `de511af9c8584f3a8ce5f3928681e7ac` dài8s; Leave
`be4c548506c3409391d0abd3ac8e5968` dài14,609365s. Wrap/Leave selection dùng
PCM24-bit, Cut dùng16-bit; stereo44100Hz. Các ID chỉ tham chiếu evidence local.
Prepare/collect còn TTL3600s; không dùng lại ID cũ để chạy export đè file.

Report probe plugin, negative guards, raw selection, các job calls và smoke tại
`.local/g3-live/`. Phép đo PCM/LUFS không thay nhận xét nghe loop. Hướng dẫn:
[../RENDER_PROFILES.md](../RENDER_PROFILES.md), [../VALIDATION.md](../VALIDATION.md).
# G4 compatibility fixtures

G4/server0.12.0 dùng project copies/WAV riêng trong `.local/artifacts/`; không
thay dữ liệu mẫu cũ. Serum2.1.5/Supermassive5.0.0 VST3, PPQ192, tempo ramp120→160,
selection5–9 và hash nguồn/đầu ra: [../COMPATIBILITY.md](../COMPATIBILITY.md),
[../VALIDATION.md](../VALIDATION.md). Project cần các phiên bản plugin tương ứng;
WAV mới chưa có nhận xét nghe. Không coi fixture tham chiếu là quyền phân phối VST.
