"""Error and question boxes in the look of Arkysuite, with the function names of tkinter.messagebox.
The Windows box stays only as the fallback: no tool window yet, or the window cannot be drawn (e.g. inside a crash handler)."""
from tkinter import messagebox as native

LABELS = {'ok': {'en': 'OK', 'vi': 'OK'}, 'cancel': {'en': 'Cancel', 'vi': 'Huỷ'},
          'yes': {'en': 'Yes', 'vi': 'Có'}, 'no': {'en': 'No', 'vi': 'Không'}}
_root = _look = None


def setup(root, look):
    """look: function returning (colors, language) at the time a box opens."""
    global _root, _look
    _root, _look = root, look


def _show(kind, title, message, parent, *keys):
    """keys: buttons from right to left; the first one is preselected. True only for the last one."""
    try:
        from ui_style import open_dialog, wait_dialog
        colors, lang = _look()
        labels = [LABELS[key].get(lang, LABELS[key]['en']) for key in keys]
        styles = ['plain'] * (len(keys) - 1) + ['main']
        win, answer = open_dialog(parent or _root, colors, title, message, colors['fg'], 440, list(zip(labels, styles)),
                                  alert=True)
    except Exception:
        return getattr(native, kind)(title, message, **({'parent': parent} if parent else {}))
    wait_dialog(win)
    return answer == [labels[-1]]


def showerror(title, message, parent=None):
    _show('showerror', title, message, parent, 'ok')


def showwarning(title, message, parent=None):
    _show('showwarning', title, message, parent, 'ok')


def showinfo(title, message, parent=None):
    _show('showinfo', title, message, parent, 'ok')


def askyesno(title, message, parent=None):
    return _show('askyesno', title, message, parent, 'no', 'yes')


def askokcancel(title, message, parent=None):
    return _show('askokcancel', title, message, parent, 'cancel', 'ok')
