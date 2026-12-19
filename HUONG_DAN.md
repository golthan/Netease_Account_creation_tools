# NetEase Account Creator — Hướng dẫn sử dụng

## Bản 0.3.6 · Hàng đợi Where Winds Meet

Đóng bản cũ và mở `NetEaseAccountCreator-0.3.6.exe` cùng thư mục để giữ dữ liệu. Trong ZIP, mở `NetEaseAccountCreator.exe`.

Tab **Where Winds Meet** hiển thị danh sách đã xác nhận bên trái và số còn lại bên phải. Khi mở ứng dụng, các dòng có ghi chú riêng **WWM đã xác nhận** trong `accounts.md` được đồng bộ với dữ liệu nội bộ. Nếu bản cũ thêm cả trạng thái chờ trên cùng dòng, ứng dụng giữ xác nhận. ID cũ vẫn được bảo toàn.

Sau khi tự kiểm tra tài khoản trong game, chọn đúng tên và bấm **Chuyển tiếp tài khoản tiếp theo**. Mỗi lần bấm xác nhận tài khoản đang chọn, lưu vào `accounts.md` và chuyển đến tên đầu tiên còn chờ. Bạn không cần nhập ID. Trạng thái này do bạn xác nhận, ứng dụng không kiểm tra máy chủ. Hãy đóng ứng dụng trước khi chỉnh file thủ công.

Trong tab **Lập tài khoản**, nhập tiền tố, số bắt đầu và số lượng. Tiền tố mặc định là `botgolthan`. Ứng dụng nhận 1–64 ký tự, bắt đầu bằng chữ Latin, cho phép chữ không dấu, số và dấu gạch dưới. NetEase có thể áp dụng yêu cầu riêng. Với `newname`, 165 và 2, dải dự kiến là `newname165` đến `newname166`. Chương trình kiểm tra trùng toàn bộ tên, bỏ qua khác biệt chữ hoa và chữ thường. Đợt đang dở giữ nguyên tên khi tiếp tục.

Trong tab **Where Winds Meet**, chọn **Mở launcher và bấm Enter Game**. Bạn cũng có thể chọn **Mở game khi xong đợt** ở tab đầu. Giữ launcher ở phía trước. Trong 30 giây, ứng dụng tìm nút **Enter Game** theo mẫu tiếng Anh và chỉ bấm một lần nếu nhận diện được. Nếu launcher đổi giao diện, bị che hoặc game chưa mở, hãy bấm thủ công.

### Sao chép thông tin đăng nhập

Nút **Mở launcher và bấm Enter Game** chỉ mở game. Chọn tên đang xử lý, nhấn **Sao chép tài khoản** rồi dán vào ô tên. Nhấn **Sao chép mật khẩu** để lấy mật khẩu dùng chung hiện tại từ tab Lập tài khoản rồi dán trong 20 giây. Bạn có thể dùng Ctrl+V hoặc menu Dán nếu game hỗ trợ.

Ứng dụng không theo dõi thao tác dán. Mật khẩu được xóa sau 20 giây, khi đổi tài khoản, chuyển tab hoặc đóng ứng dụng nếu clipboard vẫn giữ nội dung đã sao chép.

## Bản sửa 0.1.1

Sửa lỗi `TimeoutError` ở `form_ready` khi dữ liệu quốc gia chưa tải xong: chương trình chờ ô Country/Region sẵn sàng, chỉ mở danh sách khi cần đổi quốc gia và xác nhận Vietnam sau khi chọn. Log ghi riêng bước chọn quốc gia, điền email, xác nhận email và chọn điều khoản; thông báo lỗi không còn lặp hai lần.

Nếu đang dùng bản cũ trong thư mục dự án, đóng cửa sổ cũ rồi mở `NetEaseAccountCreator-0.1.1.exe` trong cùng thư mục. Giữ nguyên `.state` và `accounts.md`, chọn đợt chưa hoàn tất rồi nhấn **Tiếp tục**. Không bấm Bắt đầu lại cùng dải tên đã dành trước. Bản ZIP 0.1.1 dùng tên khởi chạy tiêu chuẩn `NetEaseAccountCreator.exe`.

Mở `NetEaseAccountCreator.exe` trong thư mục đã giải nén. Giữ nguyên thư mục `browsers` đi kèm; không cần cài Python hoặc mở code.

## Chạy một đợt

1. Nhập **Số bắt đầu** và **Số lượng**. Ví dụ 165 và 5 cho dải `botgolthan165` đến `botgolthan169`.
2. Kiểm tra mật khẩu dùng chung. Mật khẩu đã cấu hình được lưu bằng Windows DPAPI; nếu dùng tài khoản Windows khác, nhập lại một lần. Không lưu mật khẩu vào Markdown hoặc log.
3. Đọc và chọn ô chấp nhận điều khoản NetEase. Vùng đăng ký luôn được kiểm tra là Vietnam.
4. Nhấn **Bắt đầu**. Theo dõi trình duyệt và khung **Nhật ký chạy**. Chỉ chạy một tài khoản tại một thời điểm.
5. Tài khoản hoàn tất được tự ghi vào `accounts.md` cạnh `.exe`. Nút **Mở accounts.md** mở đúng file này.

## Nếu gặp lỗi hoặc CAPTCHA

Ứng dụng dừng cả đợt và hiển thị nguyên nhân. Không tự gửi lại form, không đổi email, không chạy sang tài khoản tiếp theo. CAPTCHA cần được xử lý trong trình duyệt. Sau khi xử lý, nhấn **Tiếp tục** để kiểm tra trạng thái hiện tại.

Nếu đã gửi đăng ký nhưng chưa xác định được kết quả, không đăng ký lại tên đó. Chọn dòng tài khoản và nhấn **Đối chiếu**. Ứng dụng kiểm tra màn hình đăng ký thành công còn mở; nếu đã đóng phiên, bạn cần tự đăng nhập, kiểm tra username/email/Vietnam/mật khẩu rồi xác nhận thủ công. Bản này chưa tự động đối chiếu bằng đăng nhập sau khi mất phiên.

Chọn đợt cũ ở ô **Đợt chưa hoàn tất** để tiếp tục. Mở lại ứng dụng luôn ở trạng thái dừng. Có thể bắt đầu đợt mới với dải không trùng; các tên đã dành trước vẫn được giữ để tránh nhầm.

**Tạm dừng / Dừng** ngừng thao tác tiếp theo và lưu trạng thái. Một yêu cầu đã gửi đến máy chủ có thể đã được xử lý; chương trình sẽ không mặc định coi yêu cầu đó là thất bại rồi gửi lại. Đóng ứng dụng có thể cần chờ thao tác trình duyệt hiện tại hết thời hạn trước khi lưu xong phiên.

## Nhật ký

Khung log có bộ lọc, sao chép, xóa hiển thị và tự cuộn. Log chỉ lưu tối đa 5.000 dòng trong phiên đang mở. Xóa hiển thị không xóa tài khoản hoặc tiến độ. Lỗi quan trọng vẫn lưu nội bộ để khôi phục.

## Mô phỏng

Chọn **Mô phỏng (không tạo tài khoản)** để thử giao diện và cách lưu. Chế độ này không truy cập NetEase hoặc Temp Mail; kết quả chỉ nằm trong `.demo/accounts.md`, được đánh dấu rõ là dữ liệu mô phỏng. Bỏ chọn để quay lại chế độ thật.

## Dữ liệu cần giữ

```text
NetEaseAccountCreator.exe
browsers/                 Thành phần trình duyệt đi kèm
accounts.md               Danh sách tài khoản thật đã xác nhận
.state/                   Tiến độ, lịch sử lỗi, mật khẩu và phiên được mã hóa
.demo/                    Chỉ có khi sử dụng chế độ mô phỏng
```

Khi di chuyển chương trình, chuyển cả thư mục. Không xóa `.state` để chạy lại một tên đã dành trước. Nếu sửa `accounts.md` khi ứng dụng đang mở, chương trình dừng để tránh ghi đè; đóng và mở lại để đối chiếu. Có thể thêm ghi chú ở cột Ghi chú và ngoài các vùng đánh dấu của chương trình; không sửa username/email của tài khoản đã xác nhận.

## Phạm vi đã triển khai

- Giao diện Windows, dải tên tùy chọn, log trực tiếp, lưu SQLite/Markdown, chống trùng, dừng lỗi và mô phỏng.
- Điều khiển trình duyệt thường để lấy email Temp Mail, mở form NetEase, đọc thư xác minh, điền username/mật khẩu và kiểm tra màn hình thành công.
- Đã kiểm tra trang đăng nhập/form đầu của NetEase và trường email Temp Mail trên website thực tế. Selector các bước sau được đối chiếu với mã giao diện công khai của NetEase.
- Luồng tạo tài khoản được kiểm thử bằng trình duyệt với website mô phỏng. **Chưa kiểm chứng việc tạo tài khoản thật từ đầu đến cuối.** Website thay đổi, hộp thư không hiển thị người gửi hoặc dịch vụ chặn đăng ký có thể khiến chương trình dừng để xử lý.
- Không vượt CAPTCHA hoặc giới hạn dịch vụ. Email tạm thời có thể hết hạn, ảnh hưởng khả năng khôi phục tài khoản.

## Dành cho người phát triển

Mã nguồn ở `netease_creator/`; chạy kiểm thử bằng `python -m pytest -q`. `build.ps1` chuẩn bị môi trường, kiểm thử và đóng gói bằng PyInstaller. Các kiểm thử dùng dữ liệu tạm và website mô phỏng, không tạo tài khoản thật. Trên môi trường sandbox chặn Windows DPAPI, chạy kiểm thử dưới tài khoản Windows bình thường với thư mục tạm có quyền ghi.

Tham chiếu: [Playwright — Browsers](https://playwright.dev/python/docs/browsers), [PyInstaller — Usage](https://pyinstaller.org/en/stable/usage.html).
