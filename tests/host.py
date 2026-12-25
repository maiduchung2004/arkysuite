"""host.py <settings.json> <tool>: hub in its own process so a test can kill it.
Prints the tool's process id once the tool is open."""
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
