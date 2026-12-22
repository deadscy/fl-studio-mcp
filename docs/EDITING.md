# C1 — chỉnh volume, pan và mute

Server/controller hiện tại 0.6.0, 37 tools. Phần dưới ghi lịch sử C1;
workflow D và receipt bổ sung xem [WORKFLOW.md](WORKFLOW.md).

Bản 0.3.0 bổ sung sáu setter cùng `fl_revert_edit`, tổng 14 tools MCP.
Phạm vi nghiệm thu thật: FL 26.1.7.5654/API 45, channel toàn cục 2 và mixer insert 17.

| Thuộc tính | Tool channel | Tool mixer | Value/expected_value |
|---|---|---|---|
| Volume | fl_set_channel_volume | fl_set_mixer_volume | Số hữu hạn 0..1, chuẩn hóa, không phải dB |
| Pan | fl_set_channel_pan | fl_set_mixer_pan | Số hữu hạn -1..1, 0 ở giữa |
| Mute | fl_set_channel_mute | fl_set_mixer_mute | Boolean true/false; không nhận 0/1 hoặc toggle |

Mỗi setter nhận `index`, `value`, `expected_name`, `expected_value`. Đọc inventory
ngay trước khi sửa. Index channel là global, không đổi theo bộ lọc group. Mixer 0
là Master; insert tối đa lấy từ count hiện tại. Expected name so khớp nguyên chuỗi.
Tên/index là kiểm tra thực dụng, không thay thế ID duy nhất nếu nhiều mục trùng tên.

Guard C1 áp dụng cả với no-op: `safeToEdit()`, stopped và Record off. Nếu hợp lệ,
controller đọc giá trị trước, đối chiếu expected, gọi đúng một setter với pickup=0
và đối chiếu read-back. Channel luôn truyền `useGlobalIndex=True`. Sai số tối đa
1e-5 là theo đơn vị chuẩn hóa/pan. Không tự chuyển dB sang volume.

Ví dụ CLI trên fixture đã có, sau khi cấu hình hai biến cổng:

```powershell
.\.venv\Scripts\python.exe -m flstudio_mcp probe list_channels --start 2 --limit 1
.\.venv\Scripts\python.exe -m flstudio_mcp probe set_channel_volume --index 2 --value 0.5 --expected-name 'B Lead - Giai điệu' --expected-value 0.75
```

Lấy `edit_id` từ phản hồi thành công rồi dùng `probe revert_edit --edit-id '<ID thực>'`,
hoặc gọi MCP `fl_revert_edit({"edit_id":"<ID thực>"})`. No-op trả changed=false và
edit_id=null. Một thay đổi thành công trả previous_value/requested_value/observed_value,
verified=true, changed=true và edit_id.

## Khi FL cập nhật trễ

Trên host này, mute mixer có thể chưa đổi ở getter trong cùng callback, nhưng đã
đổi ở callback sau. Controller giữ request chờ và chỉ đọc lại trong OnIdle. Hết
750 ms hoặc deadline request sẽ trả verification_failed. Trong khoảng chờ, đọc
inventory vẫn dùng được; thao tác ghi khác nhận busy. Không sleep trong FL, không
dùng worker thread và không gọi setter lần nữa.

Nếu timeout, verification_failed hoặc fl_api_error, lệnh có thể đã áp dụng. Đọc
lại inventory trước khi quyết định khôi phục bằng một lệnh có expected mới. Không
tự phát lại lệnh cũ. UUID/cache chỉ khử trùng trong một phiên controller.

## Khôi phục và native undo

Receipt lưu đúng một thuộc tính before/after, tên, index, số mục và operation.
`fl_revert_edit` đòi tên, count và giá trị hiện tại khớp receipt; nếu có thay đổi
xen giữa thì trả conflict. Nó không chạy undo toàn project hoặc tự sửa thuộc tính
khác. Restore thành công có receipt mới; receipt gốc bị tiêu thụ.

Chỉ giữ 32 thay đổi thành công gần nhất, gồm restore. Reload script, đóng FL hoặc
OnProjectLoad(0) xóa receipt. Load project cũng hủy xác nhận đang chờ bằng lỗi
project_changed. Receipt không tồn tại trên đĩa và không dùng qua project khác.

Probe native: tên hằng `midi.UF_KNOB` trong manual không có trên host này. Dùng giá
trị được manual ghi là 32 với `general.saveUndo`, thay volume 0.5 → 0.375 rồi
`general.undo()` vẫn đọc 0.375. Đã đặt lại 0.5 bằng setter và kiểm tra inventory.
Do đó capability native_undo=false; chưa tuyên bố API undo không bao giờ dùng được.

## Chạy nghiệm thu C1

Mở `.local/fixtures/phase-c-validation.flp` (Save As riêng từ fixture B), chọn
pattern 7, stopped, Record off, controller 0.3.0 với deferred_readback=true:

```powershell
.\.venv\Scripts\python.exe scripts\Smoke-Live.py --control-writes --channel-index 2 --mixer-index 17 --expect docs\fixtures\phase-b-expected.json
```

Test sửa/đọc lại/no-op/conflict/index cho đủ sáu thuộc tính, khôi phục qua receipt,
thử guard đang phát và dừng lại. Đọc inventory cuối so với manifest độc lập.
`control_writes_verified=true` xác nhận toàn bộ lượt qua. Script không lưu project.
Nếu phát hiện giá trị xen giữa, cleanup báo cần kiểm tra và giữ giá trị đó.

Bổ sung bản 0.5.0: cùng smoke đã qua channel 0 và **Master (mixer index 0)**,
đủ volume/pan/mute, đọc lại, no-op/conflict và restore; manifest cuối khớp.
Chưa thử native undo mọi thuộc tính, Record-on trực tiếp, automation/plugin/project
lớn hoặc host khác. Record/busy/load/timeout có tests mô phỏng. Piano Roll có cầu
nối riêng: [PIANO_ROLL.md](PIANO_ROLL.md). Routing/rename/solo, plugin và lưu/render
chưa cung cấp.
