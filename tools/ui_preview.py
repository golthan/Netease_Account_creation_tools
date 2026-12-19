import sys
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from netease_creator.ui import Application
from PIL import ImageGrab

root = tk.Tk()
app = Application(root, ROOT / '.inspection' / 'preview', smoke=True)
app.logs.append('THÔNG TIN', 'Đây là ảnh xem trước giao diện, chưa tạo tài khoản thật.', 'preview')
app.logs.append('THÀNH CÔNG', 'Đã kiểm tra vị trí file accounts.md và cơ sở dữ liệu.', 'preview')
app.logs.append('CẢNH BÁO', 'Khi gặp CAPTCHA, chương trình sẽ dừng để bạn xử lý.', 'preview')
app.render_logs()
def capture():
    root.update()
    x, y = root.winfo_rootx(), root.winfo_rooty()
    try:
        ImageGrab.grab(bbox=(x, y, x + root.winfo_width(), y + root.winfo_height())).save(ROOT / '.inspection' / 'app-preview.png')
    finally:
        app.close()
root.after(1200, capture)
root.mainloop()
