"""Cửa sổ chung chạy ở tiến trình riêng, để test tắt ngang nó: host.py <settings.json> <tool>. In mã tiến trình của tool khi tool mở xong."""
import sys
import tkinter as tk

import run_tests as t

settings, key = sys.argv[1:]
t.hub.TOOLS = [tool for tool in t.hub.TOOLS if tool[0] == key]
root = tk.Tk()
root.attributes('-alpha', 0.01)
page = t.hub.Hub(root, settings, t.hub.TOOLS, t.TestPage).page


def tell():
    if page.ready:
        print(page.proc.pid, flush=True)
    else:
        root.after(50, tell)


tell()
root.mainloop()
