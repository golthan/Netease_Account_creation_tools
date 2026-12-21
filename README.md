# NetEase Account Creator

Ứng dụng Windows có giao diện tiếng Việt để quản lý đăng ký NetEase và tiến độ WWM do người dùng xác nhận.

[Tải Windows](https://github.com/golthan/Netease_Account_creation_tools/releases/latest) · [Hướng dẫn](HUONG_DAN.md) · [Thay đổi](CHANGELOG.md) · [Các phiên bản và checksum](docs/RELEASES.md) · [Kiểm thử](VALIDATION.md)

| Tab | Công dụng |
| --- | --- |
| Tổng quan | Thống kê, tiến độ, lịch sử các đợt và thao tác WWM, xuất CSV |
| Lập tài khoản | Tiền tố và dải số tùy chọn, chọn trang mail tạm (mailtemp.vn hoặc temp-mail.io), log, tiếp tục và đối chiếu |
| Where Winds Meet | Tự vào game các tài khoản chờ, tìm kiếm, lọc trạng thái, sao chép riêng tên/mật khẩu, ghi chú, hoàn tác, Mini Mode |
| Cài đặt | Launcher, hiển thị trên cùng, âm thanh, sao lưu và khôi phục |

Giải nén gói Windows và giữ thư mục `browsers` cạnh EXE. Khi nâng cấp, đóng phiên cũ và đặt EXE mới trong cùng thư mục dữ liệu. Bản mới đọc dữ liệu cũ khi khởi động. Có chế độ Mô phỏng với kho dữ liệu riêng.

![Giao diện WWM với dữ liệu minh họa](docs/wwm.png)

Nút **Tự vào game các tài khoản chờ** lần lượt mở launcher, đăng nhập, đồng ý chính sách, bấm Start, chọn chế độ mặc định tới Enter Jianghu rồi tắt game ở màn hình tải và ghi Đã xác nhận. Tài khoản hiện nút Resume thay cho Start được ghi Đã xác nhận ngay. Chương trình nhận diện màn hình bằng ảnh chụp cửa sổ game (tỉ lệ 16:9) và điều khiển chuột/bàn phím thật, nên cần chạy bằng **Run as administrator** vì launcher chạy quyền Administrator, và không dùng máy trong lúc chạy.

Nút chuyển tiếp ghi nhận tài khoản đang chọn là đã xác nhận WWM. Chương trình không truy vấn trạng thái nhân vật trên máy chủ. Tên và mật khẩu được sao chép bằng hai nút độc lập.

Dữ liệu nằm trong `accounts.md`, `.state/`, `.demo/` và `backups/`. Các mục này được loại khỏi Git và Releases. Kho mật khẩu và phiên dùng cơ chế bảo vệ của tài khoản Windows hiện tại. Sao lưu cùng máy/tài khoản Windows giúp giữ khả năng đọc kho này.

Đóng gói tại thư mục gốc bằng PowerShell với `uv` đã cài đặt.

```powershell
.\build.ps1
```

Script chạy kiểm thử và tạo EXE/ZIP mang phiên bản khai báo trong mã nguồn. Gói Windows chứa trình duyệt cần thiết. Không cần file spec riêng hoặc dữ liệu tài khoản để đóng gói.

GitHub Actions chạy kiểm thử Windows khi push hoặc mở pull request. Tag `v<phiên bản>` kích hoạt đóng gói và phát hành. Release hiện có được giữ nguyên. Công cụ `tools/github_releases.py` cũng hỗ trợ tải gói đã đóng gói bằng kết nối Git hiện tại, kiểm tra SHA256 do GitHub trả về và không ghi thông tin xác thực ra file.

Mã nguồn lịch sử bắt đầu từ v0.3.6. Release có tag `archive-v...` chứa gói Windows cũ. Tag archive tham chiếu mốc mã nguồn đầu tiên giữ lại và không thể dùng để tái tạo chính xác các bản cũ.
