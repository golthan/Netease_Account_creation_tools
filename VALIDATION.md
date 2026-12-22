# Kiểm thử phiên bản 0.5.4

Đã chạy thành công 71 bài kiểm thử trên Windows với Python 3.13. Bộ kiểm thử dùng dữ liệu tạm và các trang web mô phỏng.

| Nhóm | Nội dung |
| --- | --- |
| Đăng ký | Dải tên chính xác, trùng tên, biểu mẫu mô phỏng, mã xác minh, hai trang mail tạm, tự đổi mail, tự mở lại trang, dừng lỗi, khôi phục tiến độ |
| Dữ liệu | SQLite, Markdown, bảo toàn ghi chú, phát hiện chỉnh sửa ngoài, retry khi Windows tạm giữ file |
| WWM | Xác nhận, bỏ qua, gặp lỗi, ghi chú, hoàn tác, ID cũ và mở lại dữ liệu |
| Sao lưu | Snapshot SQLite, giữ 10 bản, ZIP hỏng, dữ liệu không hợp lệ, khôi phục sau gián đoạn |
| Giao diện | Chọn tài khoản, hai nút sao chép, nút launcher, Mini Mode, khôi phục và đổi chế độ |
| Kho mật khẩu | DPAPI Windows và tách dữ liệu mô phỏng |
| Tự vào game | Nhận diện 7 màn hình trên bản ghi thật ở 3 kích thước cửa sổ, thứ tự thao tác, dừng khi đăng nhập lỗi hoặc game tự đăng nhập |
| Xuất dữ liệu | CSV tiếng Việt và xử lý trường có thể bị Excel hiểu thành công thức |

Đã nâng cấp bản sao cô lập của dữ liệu cũ, mở lại hai lần và kiểm tra sao lưu/khôi phục. Số tài khoản và số xác nhận WWM được bảo toàn. Chưa áp dụng nâng cấp vào thư mục dữ liệu đang chạy của người dùng.

Mỗi bài kiểm thử giao diện chạy trong tiến trình riêng để tách vòng đời Tcl/Tk. Các kiểm thử DPAPI cần chạy dưới tài khoản Windows có quyền truy cập kho bảo vệ.

Lệnh kiểm thử tại thư mục gốc dự án.

```powershell
python -m pytest tests -q
```

Gói phát hành được kiểm tra ZIP, checksum và khởi động EXE với thư mục thử riêng. Luồng đăng ký thật và việc tạo nhân vật thật chưa được kiểm tra từ đầu đến cuối trong lần phát triển này. Nhận diện Enter Game vẫn phụ thuộc mẫu giao diện launcher và cửa sổ đang ở phía trước.
