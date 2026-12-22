## Context

ArtifactBridge cấp đường dẫn và xác minh bytes/PCM. I3 xử lý file dialog đã
được quan sát. FL render settings vẫn cần kiểm tra qua giao diện.

## Goals / Non-Goals

**Goals**

- Lưu tiến trình qua restart MCP, điều phối một bước mỗi lần gọi.
- Xác minh lại file và dữ liệu host trước khi tiếp tục.
- Giữ bằng chứng UI dispatch, output và ghi chú quan sát.

**Non-Goals**

- Tự mở dialog, bấm Start, mở API riêng hoặc suy machine identity từ file/title.
- Điều phối sáng tác, plugin, Piano Roll hoặc render selection trong run này.

## Decisions

- Dùng state root tùy chọn, revision và khóa file. Ghi intent I4 với operation ID
  trước khi chuyển xuống I3. Journal I3 xử lý duplicate và trạng thái dispatch.
- Bước `recover` đọc trạng thái I3 và yêu cầu quan sát mới để chấp nhận bằng
  chứng đã xác minh; với kết quả mơ hồ, trả hướng dẫn review và abandon.
- `complete` cần WAV đạt các kiểm tra kỹ thuật. Notes của operator ghi nhận
  quan sát trực quan, còn đánh giá nội dung hoặc nghe được lưu riêng.

## Risks / Trade-offs

- Nếu FL process đổi, dùng run mới để chọn lại nguồn. Run có TTL như artifact
  và I3 hiện có. Điều này giữ các giả định của checkpoint có thể kiểm tra được.
- Sau lỗi tạo metadata local có thể còn artifact job chưa gắn run. Giữ file và
  job để kiểm tra. Các thao tác UI phụ thuộc intent đã lưu.
