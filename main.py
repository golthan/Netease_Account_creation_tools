import argparse
import json
import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from netease_creator.core import AppError, app_directory, atomic_write
from netease_creator.ui import Application


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--smoke-test', action='store_true', help='Open UI in an isolated local test directory, then close.')
    parser.add_argument('--data-dir', type=Path)
    args = parser.parse_args()
    root = tk.Tk()
    try:
        directory = args.data_dir if args.smoke_test else None
        app = Application(root, directory=directory, smoke=args.smoke_test)
        if args.smoke_test:
            def ready():
                result = {'status': 'ok', 'tk': root.tk.call('info', 'patchlevel'), 'base': str(app.store.root), 'log_box': app.log_text.winfo_exists(), 'account_file': app.store.path.exists()}
                try:
                    from netease_creator.browser import configure_browser_path
                    from playwright.sync_api import sync_playwright
                    configure_browser_path()
                    with sync_playwright() as pw:
                        browser = pw.chromium.launch(channel='chromium', headless=True)
                        page = browser.new_page()
                        page.set_content('<title>Bundled browser works</title>')
                        result['browser'] = page.title()
                        browser.close()
                except Exception as exc:
                    result['status'] = 'error'
                    result['browser_error'] = type(exc).__name__
                finally:
                    atomic_write(app.store.root / 'smoke-result.json', json.dumps(result).encode())
                    app.close()
            root.after(800, ready)
        root.mainloop()
    except Exception as exc:
        message = str(exc) if isinstance(exc, AppError) else f'Không khởi động được ứng dụng ({type(exc).__name__}). Kiểm tra quyền ghi và dữ liệu cạnh file .exe.'
        if args.smoke_test and args.data_dir:
            atomic_write(args.data_dir / 'smoke-result.json', json.dumps({'status': 'error', 'message': message}).encode())
        else:
            root.withdraw()
            messagebox.showerror('NetEase Account Creator', message, parent=root)
        try:
            root.destroy()
        except tk.TclError:
            pass
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
