# H2 — Cài đặt và vận hành Windows / server0.14.0

H2 cung cấp cài mới, nâng cấp, gỡ có kiểm tra ownership, config merge/backup/rollback,
doctor và gói offline. Runtime dùng public APIs; không cài REA hoặc sửa registry.
Controller0.8.0/protocol1 giữ nguyên. Piano Roll vẫn cần thao tác UI có giám sát.

## Môi trường và phạm vi

| Thành phần | Phạm vi |
| --- | --- |
| Đã chạy thật | Windows hiện tại, Python3.10.11 x64, FL26.1.7.5654/API45, loopMIDI |
| Source installer | Chấp nhận Windows x64 Python3.10–3.12; 3.11/3.12 chưa nghiệm thu live |
| Bundle H2 | Windows x64/Python3.10; verifier từ chối Python minor/OS/architecture khác |
| Dependency | 44 wheel gồm server, runtime, bộ đo và dev tools; exact pins và SHA256 |
| Chưa nghiệm thu | Windows VM sạch, OS/driver khác, cài nhiều profile FL đồng thời, unattended restart |

Gói không chứa Python, FL Studio, license hoặc loopMIDI. Cài các phần này riêng.
FFmpeg từ imageio-ffmpeg0.6.0 có trong dependency bundle; `doctor` kiểm tra engine
thực thi được. Có thể đặt `FL_MCP_FFMPEG` thành executable được tin cậy của người dùng.
Hash phát hiện file khác manifest, **không phải chữ ký nhà phát hành**. Lấy ZIP và
SHA từ nguồn tin cậy; thay đồng thời manifest và file có thể vượt kiểm tra toàn vẹn.
Phiên bản wheel tái lập từ lock/cache; không cam kết ZIP giống từng byte giữa hai build.

## Cài mới

Giải nén ZIP vào thư mục riêng và chạy bằng PowerShell5.1 hoặc7. Trước đó chạy
`ports` trên máy đã có runtime, hoặc dùng tên đầy đủ từ config đang dùng; số cuối
trong tên RtMidi không phải port number trong FL. Ví dụ dưới là tên của máy nghiệm thu:

```powershell
$env:FL_MCP_REQUEST_PORT = 'FL MCP Requests 2'
$env:FL_MCP_RESPONSE_PORT = 'FL MCP Responses 2'
.\scripts\Install.ps1 -Python 'C:\path\Python310\python.exe' `
  -VenvPath 'D:\FL MCP\.venv' -ConfigPath 'D:\FL MCP\client.json' `
  -DataRoot 'D:\FL MCP\data' `
  -HardwareRoot 'D:\FL User Data\Settings\Hardware' `
  -PianoRoot 'D:\FL User Data\Settings\Piano roll scripts' -PianoResults file
```

Thay các đường dẫn bằng User data folder **thực** trong FL. Bỏ các tham số để dùng
default trong README. `-SkipController -SkipPiano` chỉ cài server. Không cần admin.
Source checkout cài từ `requirements.lock`; bundle có manifest dùng **no-index,
require-hashes**, kiểm tra runtime/inventory trước pip. Không tự đổi ExecutionPolicy
của máy. Khi chính sách cho phép chạy riêng script, có thể gọi
`powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\Install.ps1 ...`.

Installer tạo venv, kiểm tra dependencies, cài bridge và merge riêng entry
`flstudio-phase-a`; giữ server khác/custom env/options. Config thay đổi được backup
nguyên bytes ở file `.UUID.bak` cùng thư mục. Config merge thất bại giữ file cũ.
Không tự sửa cấu hình global của MCP client; nhập entry command/args/env từ JSON
theo định dạng client. `Start-Server.ps1 -ConfigPath ...` đọc env từ JSON đó.

## MIDI mapping và thoát FL

| Trong FL MIDI settings | Máy nghiệm thu |
| --- | --- |
| Requests input | Enable, FL MCP Phase A, port102 |
| Responses input | Disable |
| Responses output | port102 |
| Requests output | port101, một số khác chưa dùng |

Chỉ Responses output dùng port trùng với Requests input. H2 tái lập việc Requests
output đặt `---` trở về102 sau restart và handshake timeout. Port101/102 explicit
đã giữ được qua **hai lượt đóng hẳn/mở lại thủ công**, cùng process MCP reconnect
thành công mỗi lượt; UI sau lượt đầu được đối chiếu trực tiếp. Không sửa MIDI sau
mở lại. Chọn port khác chưa dùng nếu101/102 đã có thiết bị trên máy khác.

Trước File → Exit, gọi `fl_disconnect()` để nhả handles/lease của chính server;
tool không ghi DAW, không đóng FL và không xoá unknown writes. Lần đọc/reconnect
kế tiếp có thể mở cổng lại: tạm dừng các client khác gọi tools khi đang đóng FL.
Người dùng đóng FL, xác nhận đã thoát hẳn rồi mở lại; gọi `fl_reconnect()` và đọc
inventory mới. Không tự replay write, không giành lease từ process khác.

Đây là quy trình vận hành đã thử trên một host. Chưa xác định nguyên nhân FL tự
gán lại `---`, hoặc H1 có lượt unload MIDI nhưng chưa thoát UI; không kết luận
`disconnect` chữa mọi lỗi thoát FL. Chưa chứng nhận restart không giám sát.

## Doctor và logs

```powershell
& 'D:\FL MCP\.venv\Scripts\python.exe' -m flstudio_mcp `
  --config-file 'D:\FL MCP\client.json' doctor --live `
  --hardware-root 'D:\FL User Data\Settings\Hardware' --report 'D:\FL MCP\doctor-new.json'
```

Bỏ `--live` để chỉ kiểm tra local. Exit0 khi không có finding error; exit2 nếu
có lỗi. Report path phải mới. `--live` chỉ đọc capabilities/state rồi nhả cổng;
`live_verified=true` không chứng minh đúng project, mapping persistence, clean exit
hoặc Piano file I/O. Các phần sau vẫn cần UI/read-collect riêng. `bridge_in_use`:
gọi disconnect ở client đang giữ cổng hoặc dừng probe đó; không xoá lock để giành cổng.

Doctor không in score/notes. Log stderr và `server-<PID>.log` tại `FL_MCP_LOG_DIR`,
mỗi PID1MB +3 backups; giữ log PID cũ, chưa tự thu gom tổng dung lượng. Stdout của
`serve` chỉ dành MCP. Nếu timeout ghi, đọc connection diagnostics rồi quan sát
target độc lập; unknown writes chỉ bền trong process, journal giữ riêng workflow pending.

## Nâng cấp và rollback

Dừng MCP client/probe, sao lưu config và dữ liệu trước nâng phiên bản. Chạy lại
Install với **cùng VenvPath/ConfigPath/roots**. Nếu terminal có `FL_MCP_*`, chúng ưu
tiên hơn config cũ; bỏ biến override không mong muốn. Không truyền DataRoot mới
khi muốn giữ roots cũ. Bridge trùng source/manifest không bị viết lại; Piano state,
snapshot, receipts và handshake được giữ. Pending job cùng mode được giữ, không
tự chạy lại; pending job khác mode bị từ chối. Controller khác cần xem backup rồi
mới dùng `-ForceController`; bản cũ được flush trước replace. File Piano sửa ngoài
không bị ghi đè. Cài nhiều thành phần không phải một transaction; lỗi giữa chừng
cần xem log/backup và trạng thái từng thành phần, không tự rollback DAW.

Config rollback kiểm tra SHA của cả current và backup để chặn ghi đè sửa mới:

```powershell
& 'D:\FL MCP\.venv\Scripts\python.exe' -m flstudio_mcp restore-client `
  --path 'D:\FL MCP\client.json' --backup 'D:\FL MCP\client.json.UUID.bak' `
  --expected-current-sha256 'SHA_CURRENT' --expected-backup-sha256 'SHA_BACKUP'
```

Lấy SHA từ receipt/configure output và `Get-FileHash`; khôi phục đúng bytes và
backup thêm current revision. Rollback package riêng bằng wheel phiên bản trước
đã lưu, `python -m pip install --no-deps <old.whl>`, rồi `pip check`. Đây không tự
rollback controller/Piano/project; chỉ dùng với phiên bản/profile tương thích.
Trong H2, wheel rollback0.13 được dựng từ package đang cài, từng file đối chiếu
RECORD; nó là bản sao phục hồi local, không phải original release wheel.

## Gỡ profile

Ngắt MCP, đóng FL hoặc bỏ chọn script trước khi gỡ. Chỉ rõ roots profile cần gỡ:

```powershell
.\scripts\Uninstall.ps1 -ConfigPath 'D:\FL MCP\client.json' `
  -HardwareRoot 'D:\FL User Data\Settings\Hardware'
```

Preflight cả hai bridge trước khi xoá: từ chối file sửa ngoài, ownership khác,
state không đọc được hoặc pending Piano job. Gỡ script/manifest sở hữu, riêng
entry MCP và package; giữ venv/dependencies, state/receipts, artifact/song, logs,
backup và tệp khác. Không xoá cáp loopMIDI, mapping FL hoặc config global client.
Nếu bị gián đoạn, kiểm tra từng thành phần còn lại; không chạy xoá cả thư mục dữ liệu.

## Build và kiểm chứng

```powershell
.\.venv\Scripts\python.exe scripts\Build-Release.py --output '.local\releases\bundle-new'
.\.venv\Scripts\python.exe scripts\Verify-Release.py '.local\releases\bundle-new'
.\scripts\Test.ps1
```

Build cần internet hoặc `--wheel-cache <folder>` có tất cả dependency wheel và
build tools setuptools80.9.0/wheel0.45.1. Output phải mới; bundle không thu thập
project/config/log người dùng. Receipt ngoài ZIP ghi hash archive. Trong H2 đã
kiểm thử Windows profile tách biệt, không tương đương một Windows VM sạch.
Kết quả thực thi và bảo toàn: [VALIDATION.md](VALIDATION.md); kế tiếp: [ROADMAP.md](ROADMAP.md).
