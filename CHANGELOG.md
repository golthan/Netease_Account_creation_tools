# Lịch sử thay đổi

## 0.5.5

- Nút Sắp xếp ở tab Where Winds Meet: xếp danh sách theo tiền tố hoặc theo số thứ tự. Tài khoản tiếp theo cũng đi theo thứ tự đang chọn.

## 0.5.4

- Tạo tài khoản nhanh hơn: trong lúc chờ mã của tài khoản hiện tại, chương trình mở sẵn hộp mail và form trống cho tài khoản kế tiếp (chưa điền, chưa gửi gì).
- Mạng chập chờn khi mở trang mail (Lỗi Error ở bước Email) hoặc ở bước khác trước khi gửi đăng ký không còn dừng cả đợt: tự thử lại với mail mới, tối đa 6 lần, chờ lâu dần. Trang NetEase được mở lại tối đa 6 lần thay vì 4. Sau khi đã gửi đăng ký thì vẫn không tự thử lại.
- Tự vào game nhanh hơn: bỏ các quãng nghỉ thừa sau mỗi lần bấm chọn chế độ, đồng ý điều khoản và giữa hai tài khoản. Chờ popup điều khoản 12 giây thay vì 10 vì popup thường hiện ở khoảng giây 11.
- Bàn giao công việc giữa hai máy ở tab Tổng quan: Bàn giao đợt đã chọn chuyển các tài khoản chưa tạo sang một file, Nhận bàn giao nạp file đó ở máy kia. Email lấy dở bị bỏ và tên được giữ chỗ ở máy cũ nên hai máy không tạo trùng. Có thể gửi kèm tài khoản đã hoàn tất để làm tiếp Where Winds Meet.

## 0.5.3

- Tab Lập tài khoản có thêm nút Xóa đã chọn và Xóa phần dang dở của đợt. Chương trình hỏi lại và tự sao lưu trước khi xóa; tên đã gửi đăng ký vẫn được giữ chỗ để không đăng ký trùng.

## 0.5.2

- Popup "Slow connection" của NetEase (thỉnh thoảng hiện khi bấm Continue) được tự bấm Confirm rồi làm tiếp, không dừng cả đợt. Nếu ô nhập mã chưa hiện thì bấm Continue lại; bước gửi đăng ký cuối không bao giờ gửi lại.

## 0.5.1

- Tài khoản dán thêm vào bảng trong accounts.md (từ sổ khác) được nạp vào danh sách Where Winds Meet khi mở app, giữ nguyên trạng thái và ghi chú.
- Giao diện mới tông xanh trời nhạt: thanh tiêu đề màu, nút, ô nhập và bảng đồng bộ màu.

## 0.5.0

- Nút Tự vào game các tài khoản chờ ở tab Where Winds Meet: mở launcher, bấm Enter Game, đăng nhập, đồng ý chính sách, bấm Start, chọn mục đầu ở các màn chọn chế độ, bấm Enter Jianghu và tắt game khi thấy màn hình tải. Xong thì xác nhận tài khoản và chuyển sang tài khoản chờ tiếp theo.
- Báo rõ khi launcher/game chạy quyền Administrator mà chương trình chưa chạy Run as administrator (Windows chặn chuột và phím trong trường hợp này), cho cả nút Mở launcher và bấm Enter Game.
- Chờ 10 giây sau đăng nhập để bảng điều khoản kịp hiện rồi mới bấm Start; không bấm lại khi màn Enter Jianghu đang chuyển.
- Tài khoản hiện nút Resume thay cho Start (đã vào game trước đó): tắt game và ghi Đã xác nhận luôn.
- Nhận ra menu bằng logo game, kể cả khi chữ Start đang sáng.
- Nhận ra màn chọn chế độ cả khi chưa chọn mục nào, nên tự chọn mục đầu và bấm Next ở mọi màn tới Enter Jianghu.
- Dừng ngay khi đăng nhập thất bại, không nhận ra màn hình hoặc game đang chạy sẵn, để không vào nhầm tài khoản.

## 0.4.5

- Thêm ô Trang lấy mail ở tab Lập tài khoản để chọn mailtemp.vn hoặc temp-mail.io. Lựa chọn được lưu cho lần mở sau và áp dụng cho mail mới, kể cả khi bấm Tiếp tục một tài khoản đang chờ thư.

## 0.4.4

- Tự mở lại trang NetEase bằng tab mới khi trang lỗi hoặc quá thời gian chờ do mạng, tối đa 4 lần mở, giữ nguyên mail đang dùng.

## 0.4.3

- Tự đổi mail mới cho cùng username khi mail không nhận được thư hoặc bị NetEase từ chối, tối đa 3 mail mỗi lần chạy. Không đổi mail sau khi đã gửi đăng ký.
- Tiếp tục tài khoản bị dở khi trình duyệt đã đóng sẽ lấy mail mới thay vì chờ mail cũ.

## 0.4.2

- Lấy email và đọc mã xác minh qua mailtemp.vn thay cho temp-mail.io (bị chặn tại Việt Nam).

## 0.4.1

- Dòng Tiếp theo khớp thứ tự chuyển khi chọn tài khoản ở giữa danh sách.
- Hoàn thiện cấu hình trình duyệt trong kiểm thử GitHub Actions.
- Công cụ phát hành xử lý annotated tag và chỉ công khai bản mới sau khi tải đủ asset.

## 0.4.0

- Bốn tab Tổng quan, Lập tài khoản, Where Winds Meet và Cài đặt.
- Tìm kiếm tên, email, ghi chú và lọc trạng thái WWM.
- Xác nhận, tạm bỏ qua, gặp lỗi, đưa về chờ và hoàn tác có lịch sử lưu bền vững.
- Mini Mode sử dụng cùng tài khoản đang chọn với cửa sổ chính.
- Ghi chú và mật khẩu riêng cho từng tài khoản. Hai nút sao chép luôn độc lập.
- Sao lưu SQLite, Markdown và kho dữ liệu Windows. Giữ 10 bản gần nhất.
- Kiểm tra bản sao lưu trước khôi phục, tạo bản sao hiện trạng và tiếp tục khôi phục sau gián đoạn.
- CSV tương thích Excel, tiến độ WWM, lịch sử đợt và âm thanh tùy chọn.
- Ghi nhớ launcher, kích thước cửa sổ, tab, tiền tố và tùy chọn hiển thị trên cùng.
- Tạm dừng sau tài khoản hiện tại. Dừng ngắt tác vụ ở điểm kiểm tra tiếp theo.
- Tách kho mật khẩu mô phỏng, giới hạn phạm vi pytest và bỏ phụ thuộc vào file spec riêng khi đóng gói.
- Kiểm thử Windows trên GitHub Actions và phát hành từ tag phiên bản.

## 0.3.6

- Hai nút sao chép riêng cho tên và mật khẩu.
- Nút mở launcher chỉ mở game.

## Các bản trước 0.3.6

Giữ các gói Windows lịch sử trong Releases với tag `archive-v<phiên bản>`.
Không có mã nguồn chính xác của các gói này. Các tag archive tham chiếu mốc mã nguồn đầu tiên đã giữ lại.
