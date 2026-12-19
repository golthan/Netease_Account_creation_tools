# NetEase Account Creator

Ứng dụng Windows quản lý các đợt đăng ký NetEase và theo dõi tài khoản đã được người dùng xác nhận trong **Where Winds Meet**. Giao diện tiếng Việt, dữ liệu lưu trên máy.

[Hướng dẫn sử dụng](HUONG_DAN.md) · [Kiểm thử](VALIDATION.md) · [Các mốc mã nguồn](https://github.com/golthan/Netease_Account_creation_tools/tags) · [Bản phát hành](https://github.com/golthan/Netease_Account_creation_tools/releases)

## Chọn bản phù hợp

| Bạn cần | Tìm ở đâu |
| --- | --- |
| Xem mã nguồn v0.3.6 | [Tag v0.3.6](https://github.com/golthan/Netease_Account_creation_tools/tree/v0.3.6) |
| Chạy trên Windows bằng EXE | Tìm gói `NetEaseAccountCreator-Windows-<phiên bản>.zip` trong **Assets** của bản phát hành, nếu đã được đăng |
| Tự đóng gói | Xem [Đóng gói trên Windows](#đóng-gói-trên-windows) |

Các file **Source code** do GitHub tạo chỉ chứa mã nguồn. Nếu trang Releases còn trống, chưa có gói Windows nào được phát hành tại đó.

## Hai tab chính

| Tab | Chức năng |
| --- | --- |
| **Lập tài khoản** | Chọn tiền tố và dải số, kiểm tra trùng tên, theo dõi nhật ký, dừng khi gặp lỗi và tiếp tục đợt đang dở. |
| **Where Winds Meet** | Mở launcher, xem danh sách đã xác nhận, sao chép riêng tên hoặc mật khẩu và chuyển đến tài khoản tiếp theo. |

**Chuyển tiếp tài khoản tiếp theo** ghi nhận xác nhận của bạn cho tài khoản đang chọn. Hãy kiểm tra đúng tên trước khi bấm. Ứng dụng không truy vấn máy chủ game để xác minh trạng thái nhân vật.

## Sử dụng gói Windows

1. Giải nén toàn bộ gói vào thư mục có quyền ghi. Giữ thư mục `browsers` cạnh file EXE.
2. Mở `NetEaseAccountCreator.exe`. Chọn **Mô phỏng** để thử giao diện với dữ liệu riêng.
3. Khi nâng cấp, đóng ứng dụng và sao lưu cả `.state` và `accounts.md` trước khi thay file chương trình.

## Dữ liệu và quyền riêng tư

| Vị trí | Nội dung |
| --- | --- |
| `.state/` | Cơ sở dữ liệu, tiến độ và thông tin phiên cục bộ |
| `accounts.md` | Tên tài khoản, email, thời gian tạo và ghi chú WWM |
| `.demo/` | Dữ liệu mô phỏng |

Không đăng các thư mục và file này lên GitHub hoặc đính kèm vào bản phát hành. Đóng ứng dụng trước khi sửa Markdown. Chỉ sao lưu `accounts.md` sẽ thiếu dữ liệu để tiếp tục đợt đang dở.

## Đóng gói trên Windows

Chạy trong PowerShell tại thư mục gốc dự án với `uv` đã cài đặt.

```powershell
.\build.ps1
```

Script chuẩn bị Python 3.13, cài thư viện, tải Chromium, chạy kiểm thử và đóng gói bằng PyInstaller. Tìm kết quả trong thư mục `dist\`.

## Lịch sử phiên bản

| Phiên bản | Thay đổi chính |
| --- | --- |
| **0.3.6** | Tách hai nút sao chép và bỏ theo dõi thao tác dán |
| 0.3.4 – 0.3.5 | Thử nghiệm chuyển nội dung clipboard sau khi dán |
| 0.3.3 | Xác nhận WWM không cần ID và đồng bộ ghi chú Markdown |
| 0.3.2 | Nhận diện nút Enter Game trên launcher |
| 0.3.1 | Thêm hàng đợi xác nhận WWM |
| 0.3.0 | Tách hai tab và cho phép đổi tiền tố |
| 0.2.0 – 0.2.1 | Bổ sung chức năng Where Winds Meet |
| 0.1.1 | Sửa lỗi chờ biểu mẫu đăng ký |

Lịch sử Git của dự án bắt đầu từ **v0.3.6**. Các phiên bản trước đó được tổng hợp từ tài liệu đi kèm các gói Windows cũ.
