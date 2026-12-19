# Kiểm chứng bản 0.1.0

## Bổ sung cho bản 0.1.1

- Tái hiện trên form NetEase thật: trường quốc gia còn trống khi form vừa hiện; bản cũ bấm vào quá sớm và chờ `get_by_text("Vietnam")` đến hết 8 giây dù Vietnam xuất hiện sau đó trong giá trị input.
- Bản sửa chờ dữ liệu quốc gia hoặc danh sách đang mở, chọn đúng nút Vietnam trong danh sách khi cần, rồi xác nhận giá trị đã chọn. Đã kiểm tra điền form thật đến bước điều khoản, không bấm gửi đăng ký.
- Bổ sung bốn bài kiểm thử: quốc gia mặc định tải chậm, đổi từ quốc gia khác, tiếp tục khi danh sách đang mở và thông báo lỗi xác định đúng ô email mà không lộ giá trị email.

Ngày kiểm tra: 09/11/2026, Windows 11 x64.

## Đã kiểm tra

- 12 bài kiểm thử trong `tests/` đã chạy đạt: dải chính xác, chặn trùng, nhập sổ cũ, giữ ghi chú, phát hiện chỉnh sửa ngoài, khôi phục sau lỗi ghi file, khóa một tiến trình, Windows DPAPI, che dữ liệu log, OTP có số 0 đầu, dừng khi tài khoản thứ hai lỗi, khôi phục phiên bị ngắt, luồng trình duyệt mô phỏng và thao tác giao diện mô phỏng. Một số bài bao phủ nhiều tình huống.
- Bản `NetEaseAccountCreator.exe` mở và tự đóng thành công, tải được Tk và khởi chạy trình duyệt đi kèm khi PATH không chứa Python hoặc Node cài ngoài.
- Bản sao `.exe` chạy được trong thư mục có dấu tiếng Việt và khoảng trắng; khi mở từ thư mục làm việc khác, vẫn ghi `accounts.md` cạnh bản sao `.exe`.
- Đã xem ảnh giao diện Windows: cấu hình đợt, bảng tài khoản, danh sách đợt chưa hoàn tất, khung log và bộ lọc hiển thị được.
- Mật khẩu theo spec được lưu trong bản bàn giao bằng Windows DPAPI của tài khoản người dùng hiện tại; không hardcode mật khẩu trong mã ứng dụng.

## Kiểm tra website thực tế

- Mở được Account Center, nút ảnh `nt_passport`, popup đăng nhập và form Register.
- Kiểm tra được tên trường email, xác nhận email, vùng Vietnam và checkbox bắt buộc.
- Đối chiếu trường code/nickname/hash_password/confirmPassword và màn hình thành công với mã giao diện công khai NetEase.
- Mở được Temp Mail và xác nhận trường email có giá trị; đối chiếu cấu trúc danh sách thư, địa chỉ người gửi trong thuộc tính title và vùng đọc thư với mã giao diện công khai của trang.

## Chưa được chứng minh

- Chưa chạy một lượt đăng ký thật từ đầu đến cuối; các bài trình duyệt tạo tài khoản chỉ dùng dữ liệu mô phỏng qua Playwright route.
- Chưa đo tốc độ tạo tài khoản thật hoặc xác nhận dịch vụ chấp nhận một đợt đăng ký hàng loạt.
- Chưa kiểm tra trên máy Windows sạch khác; thử nghiệm bản đóng gói dùng máy hiện tại với PATH giới hạn.
- Khôi phục sau khi mất màn hình thành công có thể cần người dùng đăng nhập và đối chiếu thủ công. Ứng dụng không tự suy ra thành công hoặc gửi lại đăng ký trong trường hợp này.

Các kiểm thử không tạo tài khoản NetEase thật. File kết quả của mô phỏng được tách khỏi bản bàn giao.
