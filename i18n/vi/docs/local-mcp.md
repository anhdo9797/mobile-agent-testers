# Test app trên máy cá nhân bằng Codex hoặc Claude Code

Mở Codex hoặc Claude Code để giao việc bằng tiếng Việt. Agent dùng MCP điều khiển thiết bị, chụp ảnh sau mỗi thao tác và mở báo cáo trên trình duyệt. Bạn dùng tài khoản đã đăng nhập trong CLI. Luồng này không cần GitHub Actions, API key riêng hay bước kiểm tra quota. Phiên test vẫn tiêu thụ hạn mức của client.

## 1. Cài một lần

Dùng macOS hoặc Linux, Python 3.10 trở lên, có venv. Trong thư mục repo, chọn **một** lệnh phù hợp với CLI đã cài.

```bash
./local.sh setup codex
./local.sh setup claude
./local.sh setup both
```

Script tạo môi trường Python riêng và đăng ký MCP tên `mobile-qa` ở cấp người dùng. Mở lại client trong dự án bạn tin cậy. Kiểm tra bằng `codex mcp get mobile-qa` hoặc `claude mcp get mobile-qa`. Nếu di chuyển thư mục repo, xem [cách đăng ký lại](../../../docs/local-mcp.md).

## 2. Chuẩn bị thiết bị

- **Android** — Mở emulator hoặc kết nối máy test, bật USB debugging và cho phép máy tính kết nối. Chạy `adb devices`. Dùng app đã cài hoặc một file APK. Nếu thiếu `aapt2` và `apkanalyzer`, cung cấp cả package name. Lệnh cài APK có thể cập nhật bản cũ. Với AAB hoặc bộ APK tách, cài trước rồi dùng package name.
- **iOS** — Cần Mac, Xcode, Simulator đang chạy và AXe. Cài bằng `brew install cameroncooke/axe/axe`. Dùng thư mục `.app` build cho Simulator hoặc bundle ID đã cài. Chưa hỗ trợ iPhone thật hay IPA từ App Store.

Chạy `./local.sh doctor` để xem ID thiết bị và danh sách persona. Chỉ cần chuẩn bị nền tảng muốn test. Nếu có nhiều máy, ghi rõ ID trong yêu cầu. Mỗi phiên MCP chạy một persona trên một thiết bị tại một thời điểm. Persona định hướng hành vi. Agent dùng cỡ chữ, ngôn ngữ, giao diện và dữ liệu hiện có trên thiết bị.

## 3. Giao việc trong Codex hoặc Claude Code

Thay đường dẫn và thông tin app trong các mẫu dưới đây.

> Dùng mobile-qa test APK /Users/me/Downloads/app-debug.apk trên Android, package com.example.demo, persona malik. Đọc PRD.md trong dự án và đưa tiêu chí nghiệm thu phần onboarding vào mission. Kiểm tra luồng chính, nhập sai, bỏ trống, nhấn liên tục, quay lại và thử lại. Chỉ dùng dữ liệu test. Ghi từng lỗi kèm ảnh bằng qa_issue. Kết thúc bằng qa_finish, ghi rõ phần chưa test và trả link báo cáo tiếng Việt.

> Dùng mobile-qa test app com.example.demo đã cài trên emulator-5554. Không cài lại. Kiểm tra đăng nhập và khôi phục sau lỗi. Mở báo cáo web.

> Dùng mobile-qa test /Users/me/Builds/Debug-iphonesimulator/Demo.app trên iOS Simulator với persona clara. Kiểm tra bàn phím che nút và thao tác quay lại. Ghi lỗi kèm ảnh và hoàn tất báo cáo.

Client đọc PRD theo quyền của nó và chuyển phần yêu cầu cần test vào `mission`. MCP nhận đường dẫn tuyệt đối đến bản build. Khi app đang chạy, trang web tự cập nhật ảnh, lỗi và bước tái hiện. Sau `qa_finish`, Android có thêm **Open app map** để xem bản đồ và trace ECR. iOS có báo cáo và ảnh.

## 4. Mở lại báo cáo

Link trong phiên chat hoạt động khi MCP còn phục vụ báo cáo đó. Nếu đóng client hoặc chuyển sang lần test mới, dùng `qa_report` trong chat hoặc chạy lệnh dưới đây và giữ Terminal mở.

```bash
./local.sh report
# Hoặc chọn lần chạy cụ thể
./local.sh report <run-id> --port 8765
```

Web chỉ lắng nghe ở 127.0.0.1. Mỗi lần mở có link riêng kèm token. Dữ liệu nằm trong `runs/<run-id>/` gồm `SUMMARY.md`, `local.json`, ảnh, `report.md`, `findings.json` và trace Android. Nếu client ngắt giữa chừng, ảnh và lỗi đã ghi vẫn còn. Khi một thao tác bị timeout, xem lại màn hình trước khi thử lại.

**Quyền riêng tư** — Chỉ dùng máy và tài khoản test. Agent có thể nhìn thấy thông báo hay nội dung nhạy cảm. Ảnh và chữ trên màn hình được chuyển cho client và có thể được gửi đến nhà cung cấp model. File local có thể chứa cả nội dung đã nhập, được Git bỏ qua và lưu không mã hóa. Không chia sẻ link hay thư mục kết quả. Chế độ local không tự chặn mạng, xóa dữ liệu app hoặc thu log crash toàn máy. Tránh thao tác mua thật, bấm quảng cáo và xóa dữ liệu.
