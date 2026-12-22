# NetEase Account Creator 0.5.5

Đóng phiên cũ, mở `NetEaseAccountCreator-0.5.5.exe` trong cùng thư mục để giữ tiến độ. Nếu tải ZIP từ GitHub, giải nén toàn bộ gói. Giữ thư mục `browsers` và `.state` cạnh EXE.

| Tab | Cách sử dụng |
| --- | --- |
| Tổng quan | Xem tiến độ và lịch sử. Nhấp đúp một đợt để xem tài khoản ở tab Lập tài khoản. CSV có thể mở bằng Excel. |
| Lập tài khoản | Chọn tiền tố, số bắt đầu và số lượng. Bắt đầu hoặc tiếp tục đợt. Dừng khi có lỗi. |
| Where Winds Meet | Tìm theo tên, email hoặc ghi chú. Lọc trạng thái, chọn tài khoản từ bảng hoặc hộp chọn. Nút Sắp xếp đổi giữa xếp theo tiền tố và theo số thứ tự. |
| Cài đặt | Lưu đường dẫn launcher, tùy chọn hiển thị trên cùng, âm thanh và sao lưu tự động. |

Trong tab WWM, bấm **Mở launcher và bấm Enter Game**. Nút này chỉ mở game. Giữ launcher phía trước để chương trình tìm nút Enter Game trong tối đa 30 giây. Nếu nhận diện thất bại, chương trình thông báo để bạn bấm trực tiếp.

**Tự vào game các tài khoản chờ** chạy lần lượt từ tài khoản đang chọn: mở launcher, đăng nhập, bấm Đồng ý, Start, chọn mục đầu tiên ở các màn Guidance, Controls, Difficulty, Social rồi Enter Jianghu. Nếu sau đăng nhập menu hiện nút Resume thay cho Start, tài khoản đã vào game trước đó nên chương trình tắt game và ghi Đã xác nhận luôn. Khi màn hình tải hiện ra, chương trình tắt game, ghi Đã xác nhận và sang tài khoản chờ tiếp theo. Launcher Where Winds Meet chạy bằng quyền Administrator, nên hãy mở NetEase Account Creator bằng chuột phải → **Run as administrator**, nếu không Windows sẽ chặn các cú bấm. Trước khi bấm: tắt game, để cửa sổ game tỉ lệ 16:9 (ví dụ 1600x900), không dùng chuột trong lúc chạy. Bấm lại nút để dừng.

Bấm **Sao chép tài khoản**, dán vào game. Bấm **Sao chép mật khẩu**, dán trong 20 giây. Chương trình không theo dõi Ctrl+V. Mật khẩu riêng của tài khoản được ưu tiên, nếu chưa lưu riêng thì dùng ô mật khẩu chung ở tab đầu. **Đặt mật khẩu riêng** chỉ lưu giá trị trong ứng dụng, không đổi mật khẩu trên NetEase.

Sau khi tự đăng nhập và kiểm tra nhân vật, bấm **Chuyển tiếp tài khoản tiếp theo**. Chương trình lưu xác nhận vào cơ sở dữ liệu và `accounts.md`, rồi chọn tên tiếp theo đang chờ theo thứ tự sắp xếp của danh sách.

| Thao tác WWM | Kết quả |
| --- | --- |
| Tạm bỏ qua | Ghi trạng thái tạm bỏ qua và chuyển sang tài khoản đang chờ tiếp theo |
| Gặp lỗi | Ghi trạng thái gặp lỗi rồi chuyển tiếp |
| Đưa về chờ | Đưa tài khoản đang chọn về danh sách chờ |
| Hoàn tác | Hoàn tác thao tác WWM hoặc ghi chú gần nhất và chọn lại tài khoản đó |
| Lưu ghi chú | Giữ ghi chú qua các lần đóng/mở chương trình |
| Mini Mode | Cửa sổ nhỏ với cùng tài khoản và các nút sao chép, chuyển tiếp |

Có thể tìm lại tài khoản tạm bỏ qua hoặc gặp lỗi bằng bộ lọc, rồi đưa về chờ. Dòng Tiếp theo hiển thị tối đa ba tên đang chờ.

Ô **Trang lấy mail** chọn mailtemp.vn hoặc temp-mail.io. Khi một trang bảo trì hoặc bị chặn, đổi sang trang kia rồi bấm Bắt đầu hoặc Tiếp tục. Tài khoản chưa gửi đăng ký sẽ lấy mail mới từ trang vừa chọn.

Khi mail không nhận được thư xác minh sau 180 giây, chương trình bỏ mail đó và lấy mail mới cho cùng username, tối đa 3 mail rồi mới dừng đợt. Muốn đổi ngay, bấm **Địa chỉ mới** trên trang mailtemp.vn trong lúc chờ thư. Sau khi đã gửi đăng ký, chương trình không tự đổi mail.

Trong lúc chờ mã, chương trình mở sẵn cửa sổ mail và form trống cho tài khoản kế tiếp để tiết kiệm thời gian; đừng đóng các cửa sổ này.

Nếu trang NetEase không tải được trước khi điền form, chương trình tự mở lại bằng tab mới, tối đa 6 lần rồi mới dừng đợt. Nếu mất mạng ở trang mail hoặc bước khác trước khi gửi đăng ký, chương trình bỏ mail dở, chờ lâu dần rồi thử lại với mail mới, tối đa 6 lần. Sau khi đã gửi đăng ký thì không tự thử lại.

**Tạm dừng** chờ xử lý xong tài khoản đăng ký hiện tại rồi dừng. **Dừng** yêu cầu ngắt tại điểm kiểm tra tiếp theo, có thể cần đối chiếu nếu đã gửi đăng ký. Cả hai đều cần bạn bấm Tiếp tục để chạy lại.

**Xóa đã chọn** xóa các tài khoản đang chọn trong bảng (giữ Ctrl hoặc Shift để chọn nhiều). **Xóa phần dang dở của đợt** xóa mọi tài khoản chưa hoàn tất của đợt đang xem và giữ lại tài khoản đã hoàn tất. Chương trình hỏi lại và tự sao lưu trước khi xóa; muốn lấy lại thì dùng Khôi phục từ ZIP trong Cài đặt. Tài khoản trên NetEase không bị xóa.

## Bàn giao sang máy khác

1. Máy cũ: dừng đợt đang chạy, mở tab Tổng quan, chọn đợt trong Lịch sử các đợt đăng ký (giữ Ctrl để chọn nhiều) rồi bấm **Bàn giao đợt đã chọn** và lưu file.
2. Chép file sang máy mới (cần bản 0.5.4 trở lên), bấm **Nhận bàn giao** và chọn file.
3. Nhập mật khẩu dùng chung ở tab Lập tài khoản, chọn đợt và bấm **Tiếp tục**.

Tài khoản chưa tạo rời khỏi máy cũ; email và phiên trình duyệt lấy dở bị bỏ, máy mới lấy email mới. Tài khoản đã gửi đăng ký nhưng chưa rõ kết quả ở lại máy cũ để đối chiếu. File không chứa mật khẩu nhưng có email nếu gửi kèm tài khoản đã hoàn tất. Mỗi file chỉ nhận trên một máy. Sau khi bàn giao, đừng khôi phục bản sao lưu cũ ở máy cũ vì các tài khoản đã chuyển sẽ hiện lại và có thể bị tạo trùng.

## Sao lưu và khôi phục

Sao lưu tự động được bật sẵn, chạy khi mở, khi hoàn tất đợt hoặc đóng ứng dụng và mỗi 10 phút nếu dữ liệu thay đổi. Chương trình giữ 10 ZIP gần nhất trong `backups/`. Bản sao lưu gồm SQLite, Markdown, cấu hình và các tệp kho Windows đã bảo vệ. Chọn **Sao lưu ngay** khi cần bản riêng trước một thay đổi.

Để khôi phục, dừng đợt đang chạy, vào Cài đặt và chọn **Khôi phục từ ZIP**. Chương trình kiểm tra ZIP trên bản sao, hỏi xác nhận thay thế và tạo bản sao hiện trạng trước khi áp dụng. Yêu cầu khôi phục được lưu để tiếp tục khi mở lại nếu bị gián đoạn. Giữ nguyên `.state` khi gặp lỗi khôi phục.

Dữ liệu thử ở `.demo/` và mật khẩu mô phỏng được lưu riêng. Đóng ứng dụng trước khi sửa `accounts.md` bên ngoài. Các ghi chú WWM đã xác nhận từ bản cũ được đồng bộ khi mở bản mới. ID cũ được giữ lại.

Bản phát hành và mã nguồn nằm tại [GitHub](https://github.com/golthan/Netease_Account_creation_tools). Tệp Source code trên GitHub chỉ chứa mã nguồn. Chọn ZIP Windows trong Assets để chạy chương trình.
