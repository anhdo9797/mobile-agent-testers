# Kiểm thử Android trên máy cá nhân

## 1. Mở dashboard

Từ thư mục gốc của bản clone hiện có, chạy các lệnh sau. Nếu có thay đổi local, hãy giữ lại trước khi chuyển nhánh.

```bash
git fetch origin
git switch feat/local-qa-harness-v2
git pull --ff-only origin feat/local-qa-harness-v2
python3 -m harness.web
```

Trình duyệt tự mở. Nếu cần mở thủ công, dùng **toàn bộ liên kết** in trong Terminal, gồm phần sau dấu `#`. Mỗi lần khởi động có khóa mới. Không chia sẻ liên kết. Giữ Terminal mở trong lúc chạy. Nhấn Ctrl+C để dừng. Khi cổng bận, dùng `python3 -m harness.web --port 8081`. Có thể thêm `--no-open`.

| Việc cần làm | Chuẩn bị |
|---|---|
| Mở dashboard, nhập tài liệu, tìm case | macOS hoặc Linux, Python 3.9+ có SQLite FTS5 |
| Lập kế hoạch và rà soát | Claude Code CLI đã đăng nhập, chạy được lệnh `claude` từ cùng Terminal |
| Đọc PDF | Nếu thiếu, trên Mac có Homebrew dùng `brew install poppler`. Cũng hỗ trợ `pypdf` trong cùng môi trường Python. Có thể dán nội dung thay thế |
| Đọc APK | Android SDK Build-Tools có `aapt` hoặc `aapt2`, hoặc dùng `apkanalyzer` |
| Chạy trên máy | Android SDK Platform-Tools có `adb`, emulator đã khởi động và mở khóa hoặc máy QA thật được cho phép |

Dashboard tự tìm SDK trong `ANDROID_HOME`, `ANDROID_SDK_ROOT`, `~/Library/Android/sdk` và `~/Android/Sdk`. Nếu thay đổi PATH, khởi động lại dashboard. Dấu ✓ ở thanh bên chỉ xác nhận tìm thấy lệnh. Hãy chạy thử một phiên nhỏ để kiểm tra đăng nhập và khả năng nhận ảnh.

Mặc định tắt kiểm tra quota. Không cần cấu hình status line, token hay API key. Giới hạn của nhà cung cấp vẫn áp dụng. Bản này sử dụng Claude CLI. Chưa tích hợp Codex CLI.

## 2. Lần đầu, thử với hai case

1. Tạo dự án, chọn **Theo yêu cầu**. Bỏ qua APK và thiết bị nếu chỉ muốn xem kế hoạch.
2. Điền tính năng `Đăng nhập OTP`. Dán đoạn ví dụ bên dưới vào ô yêu cầu. Khi test app thật, thay bằng nội dung thực tế, gồm cả nhãn nút và kết quả nhìn thấy được.
3. Mở **Cấu hình phiên**, chọn tối đa 2 case và 5 thao tác mỗi case. Nhấn **Chỉ lập kế hoạch**.
4. Xem bước test, kết quả mong đợi, trích dẫn, nguồn và phần còn thiếu. Có thể tải CSV hoặc JSON.
5. Để thực thi nguyên kế hoạch, bấm **Chạy kế hoạch này**, chọn APK và thiết bị ở bước tiếp theo. Mỗi lần thực thi tạo một phiên mới. Kế hoạch cũ được giữ lại.

```text
# Đăng nhập OTP
Màn hình có ô Mã OTP và nút Xác nhận.
Khi để trống và nhấn Xác nhận, phải hiện Vui lòng nhập mã.
Khi nhập 5 chữ số và nhấn Xác nhận, phải hiện Mã gồm 6 chữ số.
Cả hai trường hợp đều giữ người dùng ở màn hình nhập OTP.
```

## 3. Chọn APK, PRD và thiết bị

- **APK**. Kéo thả hoặc chọn tệp. Cũng có thể mở **Hoặc nhập đường dẫn trên máy này** rồi nhập `~/Downloads/app-qa.apk` hoặc đường dẫn tuyệt đối không có dấu nháy. Bấm **Đọc APK**. Kiểm tra package, phiên bản, versionCode và SHA-256. Chỉ dùng APK độc lập đã ký, tối đa 1 GB. Chưa hỗ trợ AAB, APKS hoặc bộ split.
- **PRD**. Chọn MD/TXT UTF-8, DOCX hoặc PDF có lớp văn bản, tối đa 20 MB và 500.000 ký tự sau khi đọc. Với ảnh scan, cần OCR trước. Có thể dán nội dung ngắn, nhấn **Lưu và phân tích đoạn vừa dán** để tạo phiên bản TXT hoặc dùng trực tiếp làm yêu cầu. Hệ thống tách theo tiêu đề, dò từ khóa và gợi ý dòng quy tắc. Xem lại nội dung trích xuất, đặc biệt với bảng hoặc tài liệu nhiều cột. Số dòng tính trên văn bản đã trích. Chọn mục liên quan và bổ sung mô tả trong giới hạn 24.000 ký tự mỗi phiên. Hãy tách PRD lớn theo tính năng.
- **Thiết bị**. Mở emulator trong Android Studio, bấm **Quét lại**, chọn đúng serial. Chỉ dùng thiết bị QA riêng và bản build đã tắt giao dịch, quảng cáo, tin nhắn và tài khoản thật. Ô xác nhận do người chạy chịu trách nhiệm. Công cụ không thể tự biết backend có phải môi trường thử hay không.
- **Cài APK và chạy test**. Nếu có package cũ, chỉ chọn cập nhật sau khi xác nhận đó là bản QA. Không tự gỡ ứng dụng, hạ phiên bản hoặc xóa dữ liệu. Sau khi cài, so sánh SHA-256 của APK trên thiết bị với bản đã chọn. Với kế hoạch mới, tiến trình lập case, rà soát rồi chạy theo ưu tiên. Mỗi case khởi động lại ứng dụng, dữ liệu cũ có thể còn.

### Khi chưa có PRD

Chọn **Khám phá APK**, chọn APK và thiết bị, nhập mục tiêu cần khám phá. Nếu để trống sẽ dùng điều hướng. Công cụ lấy các nhãn UI ở màn hình đầu làm ngữ cảnh và tiếp tục quan sát trên thiết bị. Đây là khám phá có giới hạn thao tác. Không có căn cứ nghiệp vụ để tự xác nhận PASS hay FAIL.

### Hồi quy từ thư viện QA

Mở **Thư viện QA**, chọn CSV UTF-8 phân cách bằng dấu phẩy, tối đa 5 MB và 10.000 dòng. Ví dụ dưới đây là dữ liệu giả.

```csv
ID,Feature,Title,Steps,Expected,Actual
BUG-01,OTP,Mã ngắn,Nhập 5 số rồi xác nhận,Hiện lỗi độ dài,Không hiện thông báo
```

Chọn loại **Bug**, ghép ID với id, Feature với feature, Title với title và các cột còn lại theo tên. Nhấn **Nhập vào dự án**. Tìm từ khóa, đánh dấu case hoặc bug đã nhập rồi chọn **Test hồi quy**. Nên thêm PRD hiện hành. Mẫu chung và bug cũ là nguồn gợi ý, không đủ để kết luận phiên bản mới sai. Nguồn đã chọn chưa có case tương ứng sẽ vào phần còn thiếu. Gỡ tệp khỏi tìm kiếm chỉ thay đổi chỉ mục cho những phiên sau.

## 4. Theo dõi và đọc kết quả

Dashboard cập nhật khoảng 1,8 giây một lần. Chọn từng case và mã OBS để xem ảnh PNG, cây UI XML, nhận xét của Claude và hành động đề xuất. Dữ liệu từng bước ghi ở `step-evidence.json` khi có hành động đã thực hiện. Mở **Lịch sử & báo cáo** để xem lại sau khi đóng tab.

| Trạng thái | Cách hiểu |
|---|---|
| PASS | Điều kiện đầu, hành động, kiểm tra từng bước và kết quả UI khớp với hợp đồng đã rà soát. Chưa chứng minh trạng thái backend |
| FAIL | Kiểm tra UI sai kỳ vọng. Cần tái hiện trước khi xác nhận bug |
| NEEDS_REVIEW | Thiếu bằng chứng, thiếu quy tắc, còn nghi vấn hoặc case bị dừng giữa chừng |
| BLOCKED | Thiếu điều kiện, không tìm thấy mục tiêu an toàn hoặc cần môi trường mạng, quyền, thanh toán riêng |
| ERROR | Lỗi vận hành. Kiểm tra CLI, kết nối và dữ liệu |
| NOT_RUN | Chưa chạy |

**Đã kết thúc** chỉ nói về tiến trình. Xem từng trạng thái trước khi kết luận. Kiểm tra tự động hiện giới hạn ở text và resource ID chính xác có hoặc không xuất hiện. Gõ dữ liệu thử chỉ hỗ trợ tập ký tự ASCII giới hạn. Mỗi lần ra quyết định có thể gửi ảnh và dữ liệu UI tới Claude. Mỗi case có thể tốn tới số thao tác tối đa cộng một lượt quyết định, ngoài hai lượt lập và rà soát kế hoạch.

**Dừng phiên** gửi yêu cầu ngắt tiến trình. Trước khi **Tiếp tục**, kiểm tra lại trạng thái máy và dữ liệu. Hệ thống không lặp lại case đang dở, đánh dấu nó cần xem lại rồi đi tới case tiếp theo. Nếu cài đặt bị ngắt và không xác định được build, kiểm tra máy rồi tạo phiên mới. Đóng tab không dừng tiến trình. Mỗi tài khoản máy chỉ chạy một phiên tại một thời điểm.

Có thể tải `test-plan.csv`, `plan.json`, `SUMMARY.md`, `test-results.json`, `coverage.json`, `suspicions.md`, bản rà soát và nhật ký nạp hướng dẫn QA. Tệp ứng viên hồi quy cần được kiểm tra và chạy lại trước khi dùng lâu dài. Dashboard bản đồ màn hình cũ của upstream vẫn độc lập.

## 5. Máy thật và bảo mật

Ưu tiên emulator. Với máy QA thật, chạy `adb devices -l`, lưu bản sao `harness.example.json` vào thư mục riêng ngoài Git rồi điền đúng serial vào `android.allowed_physical_serials`. Ví dụ cho lần đầu, dùng `cp -n` để giữ nguyên bản cấu hình nếu đã có.

```bash
mkdir -p -m 700 ~/.local/share/mobile-qa-harness
cp -n harness.example.json ~/.local/share/mobile-qa-harness/qa.json
open -e ~/.local/share/mobile-qa-harness/qa.json
```

Sau khi lưu, khởi động lại với `python3 -m harness.web --config ~/.local/share/mobile-qa-harness/qa.json` và xác nhận đúng máy trên giao diện. Chỉ định cấu hình do bạn quản lý vì nó có thể chứa đường dẫn chương trình.

Dữ liệu mặc định nằm trong `~/.local/share/mobile-qa-harness/web/`, tách khỏi checkout Git. Các bản gốc APK, PRD và CSV nằm ở `projects`. Thư mục `runs` chứa dữ liệu từng phiên gồm cấu hình, kế hoạch, báo cáo, bằng chứng và `worker.log`. Chưa có dọn dữ liệu tự động. Chỉ nhập tài liệu do bạn tin cậy. Không dùng thông tin khách hàng hoặc bí mật. Ảnh và XML có thể chứa thông tin ngoài phạm vi ứng dụng. Không công khai thư mục này.

## 6. Chẩn đoán nhanh

| Hiện tượng | Cách xử lý |
|---|---|
| Trang từ chối truy cập | Mở lại liên kết đầy đủ vừa in, không dùng bookmark cũ |
| Không thấy thiết bị | Kiểm tra `adb devices -l`, mở khóa và cho phép USB debugging. Không chọn thiết bị offline hoặc unauthorized |
| Không đọc được APK | Kiểm tra SDK Build-Tools và xuất bản APK universal |
| Lỗi cài đặt hoặc xác minh hash | Xem package, chữ ký, versionCode, quyền đọc APK và lệnh sha256sum trên máy QA. Không ép gỡ ứng dụng |
| Claude thoát, hết thời gian hoặc trả JSON không hợp lệ | Kiểm tra đăng nhập bằng `claude`, phiên bản CLI hỗ trợ tùy chọn trong `harness/cli.py`, giảm số case và thu hẹp PRD. Không bỏ hạn chế công cụ |
| Thiếu bằng chứng | Kiểm tra trạng thái đầu, màn hình đang mở, selector và nhãn UI thực tế. Bổ sung quy tắc quan sát được |

Chạy kiểm thử ngoại tuyến từ thư mục gốc bằng `python3 -m unittest discover -s tests -p 'test_local_web.py' -v`. Bộ test tạo các lệnh Claude, aapt và ADB mô phỏng trong thư mục tạm. Để nghiệm thu thực tế, thử lại bằng CLI đã đăng nhập, bản QA riêng và emulator. So sánh SHA-256, thao tác, ảnh và kết quả với quan sát thủ công trước khi dùng báo cáo cho quyết định phát hành.
