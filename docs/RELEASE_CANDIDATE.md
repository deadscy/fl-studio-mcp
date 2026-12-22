# H3 — Release candidate 1.0.0rc1

**Trạng thái26/10/2026:** RC đã đủ gates và người dùng xác nhận "Nghe đạt yêu cầu
H3" cho job `cd307afc039147d19b09c53a0c83d0bc`. Được promote thành1.0.0 trong
phạm vi công bố; package/runtime final vẫn được kiểm tra riêng. Các đoạn mô tả
quy trình RC dưới đây giữ vai trò tiêu chí cho lần phát hành tiếp theo.

Candidate giữ64tools, controller0.8.0/protocol1. Mục tiêu là nghiệm thu workflow
có giám sát trên ma trận Windows/FL đã chọn. Trạng thái RC không tự đồng nghĩa
đã phát hành1.0; cần đủ gates và người dùng nghe duyệt đúng WAV nghiệm thu mới.

## Hợp đồng và bộ kiểm tra

`contracts/mcp-tools-v1.json` chốt tên, input schemas và annotations của64tools.
`scripts/Capture-Contract.py` chụp hợp đồng mà không mở MIDI; test đối chiếu từng
schema/annotation. Đây là compatibility check, không chứng minh mọi hành vi runtime.

`scripts/Check-Release.py <acceptance.json> --output <new-report.json>` đọc evidence
offline: kiểm tra SHA256/bytes, các gate bắt buộc, render job và duyệt nghe. Exit0
khi đủ điều kiện đề nghị promote; exit2 khi còn việc hoặc bằng chứng bị đổi.
Không tự đổi version, ghi DAW, ký/xuất bản hoặc thay trạng thái workflow cũ.

Các gate bắt buộc: tests, contract, guard_restore, piano, patterns,
arrangement_ui, save_reopen, render, analysis, compatibility, connection,
installation và preservation. Mỗi gate có status, scope cụ thể và evidence file
gắn SHA256/bytes. Báo cáo tổng hợp **kiểm tra liên kết của bằng chứng**; nhận xét
UI, source identity và nghe vẫn là lời xác nhận của operator/người dùng, không
được biến thành chứng nhận tự động chỉ vì có hash. Dùng nguồn và manifest tin cậy.

## Duyệt nghe và promote

Nhận xét G1/G3 không áp dụng cho WAV H3. Chỉ ghi nhận sau lời duyệt mới của chính
người dùng, với đúng job_id/SHA256 hiện tại. `release.record_listening` kiểm tra
bindings trước khi lưu; thay WAV hoặc evidence sau đó làm audit thất bại. Hàm này
không tự chứng minh ai đã nghe: operator phải giữ lời duyệt gốc làm bằng chứng.

Sau khi gates đạt và không còn critical issue trong phạm vi công bố: chạy lại
audit, cập nhật version/changelog thành1.0.0, build package/offline bundle mới,
kiểm tra package/runtime/contract và hash. Nội dung runtime hoặc dependency thay
đổi cần hồi quy tương ứng; không chuyển nguyên nhãn nghiệm thu sang binary khác.

## Phạm vi công bố

- Windows host hiện tại, Python3.10.11 x64, FL26.1.7.5654/API45, loopMIDI.
- Stock3x Osc/Fruity Balance và các target Serum2/Supermassive đã chọn ở G4;
  ghi có guard/read-back/receipt restore, không suy mọi VST/parameter/preset.
- Piano file mode tối đa512nốt: prepare chưa chạy; UI xác nhận đúng target,
  stopped/Record off, collect và read độc lập. Target identity không có API chứng minh.
- Playlist clips, plugin/preset loading, Save As và export tiếp tục dùng UI.
- PCM16/24-bit; collector kiểm tra số học và source hash, không chứng minh chất
  lượng nghe. LUFS/true peak là số đo engine đã ghi version/hash, không chứng nhận EBU.
- Mapping/thoát FL có người giám sát theo H2; chưa nghiệm thu Windows VM sạch,
  Python3.11/3.12 live, driver khác, unplug/power loss/network filesystem.
- Không dùng REA trong H3: không có câu hỏi cần binary analysis để hoàn tất các
  interface đang công bố. Nhánh R chỉ mở khi có vấn đề cụ thể và quyền phân tích phù hợp.

## Dữ liệu nghiệm thu

Raw reports, fixtures và manifest ở `.local/h3-live/`; project/WAV mới có artifact
job riêng. Bản gốc/G1/G3/G4/H1/H2 không ghi đè. Piano runtime hữu hạn32snapshots:
archive state sau tests rồi khôi phục đúng pre-test files khi không còn pending
để giữ các snapshot/receipt cũ; report H3 giữ riêng, không import vào runtime cũ.

Build bundle chạy từ **source checkout**; bundle đã giải nén dùng để cài và verify.
Hướng dẫn Windows: [WINDOWS_SETUP.md](WINDOWS_SETUP.md). Số liệu thực nghiệm và
trạng thái từng gate: [VALIDATION.md](VALIDATION.md), `.local/phase-h3-evidence.json`.
