# Changelog

## 1.4.0 — I6 / 18-11-2026

- Thêm workflow nạp preset có giám sát trên project copy, với chuẩn bị, journal,
  đọc lại kết quả và đóng lượt chưa xác minh.
- Xác minh tên plugin trên channel mới hoặc Mixer slot đã chọn. Đã thử Serum 2
  và ValhallaSupermassive trên FL thật và lưu bản thử.

## 1.3.0 — I5 / 18-11-2026

- Thêm một MCP tool chỉ đọc `fl_search_plugins` cho FL Plugin Database.
- Tìm theo tên, nhóm, loại, hãng và định dạng, phân trang và giữ đường dẫn preset.
- Ghi nguồn metadata `.nfo` và ghép mục yêu thích với mục Installed khi tên
  và loại chỉ khớp một ứng viên.

## 1.2.0 — I4 / 17-11-2026

- Thêm workflow tùy chọn Save As, mở lại project, chuẩn bị và kiểm tra WAV.
- Lưu revision, intent trước dispatch và liên kết journal I3. Recovery đọc lại
  metadata và artifact trước khi tiếp tục sau gián đoạn.
- Thêm ba MCP tools tùy chọn và CLI `delivery`. Các cấu hình dùng 64, 69 hoặc 72 tools.
- Nghiệm thu đầu cuối trên FL Studio 2026, gồm process crash có kiểm soát sau Save As.

## 1.1.0 — I3 / 13/11/2026

- Thêm agent-desktop1.2.0 native UI backend opt-in, pin executable SHA/version,
  bounded runner, local evidence;5tools bổ sung khi bật, default64tool contract giữ nguyên.
- Owned file-dialog stage/submit/review cho project Save As/reopen và WAV filename;
  fresh process/window/type/value/job guards, durable intent và không replay.
- Live Save As/collect/reopen hash giữ, WAV handoff/render UI/PCM checks và MCP
  process exit42 sau filename set. Render settings/plugin selector0ref, chưa UIA automate.
- CLI/script/optional doctor, docs và OpenSpec;543tests đạt/1skip, trong đó27desktop.
- Host sửa venv Python3.10 base mất sang3.12.16 và config Piano state root có
  backup; giữ state/receipts/handshake. Nghiệm thu Windows sạch/máy khác vẫn chờ.
- Không đổi MIDI controller0.8.0/protocol1, không tự đổi transport hoặc nạp plugin.

## 1.0.1 — I1 / 26/10/2026

- Thêm backend file opt-in, controller tách biệt, CLI install/uninstall/config,
  logs và benchmark đọc/pan roundtrip. Controller MIDI0.8.0/protocol1 giữ nguyên.
- File protocol bounded/strict JSON, một client owner, session/deadline/duplicate
  guards, durable pending trước ghi; timeout/crash giữ unknown, không retry/fallback.
  Mặc định chỉ đọc; ghi thử chỉ channel pan và receipt restore, cần bật cả hai đầu.
- Probe embedded Python/Unicode I/O, callback activation, idle/playback/modal,
  mất reply/client crash và MCP sống qua FL restart. Báo cáo: docs/FILE_BRIDGE.md.
- Giữ MIDI mặc định: prototype file vẫn phụ thuộc cấu hình kích hoạt trên host
  này, latency cao hơn. Không coi cùng64tool schemas là backend đạt đủ mọi workflow.
- Cấu hình CI Windows Python3.10/3.11/3.12; chưa chạy CI remote/Windows VM sạch.

## 1.0.0 — 26/10/2026

- Chốt H3 cho workflow có giám sát trên phạm vi host/plugin/parameter đã công bố.
- Người dùng nghe đạt WAV H3/job `cd307afc039147d19b09c53a0c83d0bc`;
  duyệt nghe gắn riêng SHA256, không chuyển lời duyệt từ G1/G3.
- RC regression: PPQ96/192, bốn plugin/parameter targets, control/steps/seek,
  Piano append/edit/restore và SaveAs/reopen score khớp, Playlist UI, render/đo.
- Hợp đồng64tools giữ nguyên; runtime/controller không đổi từ RC ngoài version.
- Giới hạn và bằng chứng: docs/RELEASE_CANDIDATE.md, docs/VALIDATION.md.

## 1.0.0rc1 — H3

- Chốt hợp đồng input schema/annotations của64MCPtools bằng snapshot và regression test.
- Thêm kiểm tra acceptance manifest offline, checksum bindings và gate nghe riêng
  theo render job/SHA; không tự phát hành hoặc coi số đo là duyệt nghe.
- Kiểm thử RC trên bản sao project, ghi/đọc/restore control/steps/plugin/Piano,
  thao tác Playlist có giám sát, Save As/reopen, render và đo.
- Runtime MIDI controller0.8.0/protocol1 giữ nguyên; ma trận/giới hạn trong docs.
- Candidate chỉ được promote khi đủ evidence gates và duyệt nghe WAV H3 hiện tại.

## 0.14.0 — H2

- `fl_disconnect`, doctor, installer Windows với roots explicit và gói offline
  exact/hash; config merge/backup/guarded rollback; gỡ chỉ file sở hữu.
- Reinstall Piano giữ state/handshake, logs riêng theo PID; thử hai restart
  thủ công với Requests output101/Responses output102. 474tests đạt, 1skip.

## 0.13.0 — H1

- Local diagnostics/reconnect, giữ unknown outcomes, nhả MIDI sau timeout/I/O,
  flush/fsync metadata, thử phục hồi/journal và project tải có giới hạn.
- 63tools, controller0.8.0/protocol1; 445tests đạt, 1skip. Xem biên bản lịch sử.

Các mốc A–G4: [docs/ROADMAP.md](docs/ROADMAP.md), [docs/VALIDATION.md](docs/VALIDATION.md).
