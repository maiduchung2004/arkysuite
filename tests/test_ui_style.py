"""Checks real pixels of an almost transparent window (PrintWindow).
Run: python tests/test_ui_style.py (from arkysuite, Python with cv2); tests/run_tests.py also runs it."""
import ctypes
import ctypes.wintypes as W
import os
import sys
import time
import tkinter as tk
import unittest
from tkinter import font as tkfont
from tkinter import ttk
from unittest import mock

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'shared'))
import message_box  # noqa: E402
import ui_style  # noqa: E402
from numfmt import NO_DATA  # noqa: E402
from rounded import RoundButton  # noqa: E402
from test_theme import contrast  # noqa: E402

SCALES = (100, 125, 150)
THEMES = ('light', 'dark')
SETTLE = 0.1
user32, gdi32 = ctypes.WinDLL('user32'), ctypes.WinDLL('gdi32')
user32.GetDC.restype = gdi32.CreateCompatibleDC.restype = gdi32.CreateCompatibleBitmap.restype = W.HANDLE
gdi32.SelectObject.restype = W.HANDLE
user32.GetDC.argtypes = (W.HWND,)
user32.ReleaseDC.argtypes = (W.HWND, W.HANDLE)
user32.PrintWindow.argtypes = (W.HWND, W.HANDLE, W.UINT)
gdi32.CreateCompatibleDC.argtypes = gdi32.DeleteDC.argtypes = gdi32.DeleteObject.argtypes = (W.HANDLE,)
gdi32.CreateCompatibleBitmap.argtypes = (W.HANDLE, ctypes.c_int, ctypes.c_int)
gdi32.SelectObject.argtypes = (W.HANDLE, W.HANDLE)
gdi32.GetBitmapBits.argtypes = (W.HANDLE, W.LONG, ctypes.c_void_p)


class ButtonFills(unittest.TestCase):
    def test_hover_and_press_look_different_and_stay_readable(self):
        for name, c in ui_style.PALETTES.items():
            words = {'': (c['fg'], 4.5), 'Accent.': (c['gold_fg'], 4.5), 'Danger.': (c['accent_fg'], 4.5),
                     'Ghost.': (c['fg'], 4.5), 'DangerGhost.': (c['bad'], 4.5), 'IconOn.': (c['accent'], 3)}
            for kind, fills in ui_style.Skin.button_fills(c).items():
                with self.subTest(theme=name, kind=kind or 'plain'):
                    self.assertEqual(len(set(fills)), 3)
                    color, need = words[kind]
                    self.assertGreaterEqual(min(contrast(color, fill) for fill in fills), need)


def pixels(widget):
    """RGB (height, width, 3) of `widget` only. Windows paints later than Tk, especially on an idle PC:
    wait until two captures SETTLE seconds apart are equal."""
    widget.winfo_toplevel().update()
    time.sleep(SETTLE)
    last = capture(widget)
    for _ in range(20):
        time.sleep(SETTLE)
        image = capture(widget)
        if np.array_equal(image, last):
            break
        last = image
    return image


def capture(widget):
    root = widget.winfo_toplevel()
    hwnd, w, h = root.winfo_id(), root.winfo_width(), root.winfo_height()
    screen = user32.GetDC(None)
    dc = gdi32.CreateCompatibleDC(screen)
    bitmap = gdi32.CreateCompatibleBitmap(screen, w, h)
    old = gdi32.SelectObject(dc, bitmap)
    user32.PrintWindow(hwnd, dc, 2)
    raw = np.zeros((h, w, 4), np.uint8)
    gdi32.SelectObject(dc, old)
    gdi32.GetBitmapBits(bitmap, raw.nbytes, raw.ctypes.data)
    image = raw[..., 2::-1]
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(dc)
    user32.ReleaseDC(None, screen)
    x, y = widget.winfo_rootx() - root.winfo_rootx(), widget.winfo_rooty() - root.winfo_rooty()
    return image[y:y + widget.winfo_height(), x:x + widget.winfo_width()]


def child_pixels(parent_image, widget):
    """Crop a direct child from the same settled frame as its siblings."""
    x, y = widget.winfo_x(), widget.winfo_y()
    return parent_image[y:y + widget.winfo_height(), x:x + widget.winfo_width()]


class UiStyleTest(unittest.TestCase):
    def open(self, theme='dark', scale=100):
        """Window as at `scale` % display scaling: sets both the Tk scaling and the default font of the entry."""
        root = tk.Tk()
        self.addCleanup(root.destroy)
        # Tk keeps the scaling for every later window of this process.
        self.addCleanup(root.tk.call, 'tk', 'scaling', root.tk.call('tk', 'scaling'))
        root.tk.call('tk', 'scaling', 96 / 72 * scale / 100)
        for name in ('TkTextFont', 'TkDefaultFont'):
            tkfont.nametofont(name, root).configure(size=-round(12 * scale / 100))
        root.attributes('-alpha', 0.01)
        style = ttk.Style(root)
        style.theme_use('clam')
        self.skin, self.colors = ui_style.Skin(root, style), ui_style.PALETTES[theme]
        self.skin.apply(self.colors)
        ui_style.apply_base_styles(style, self.colors)
        self.card = ttk.Frame(root, style='CardInner.TFrame', padding=8)
        self.card.pack(fill='both', expand=True)
        return root

    def image_color(self, name, x, y):
        return '#%02x%02x%02x' % tuple(self.skin.images[name].get(x, y)[:3])

    def test_no_limit_text_leaves_all_four_edges(self):
        for theme in THEMES:
            for scale in SCALES:
                root = self.open(theme, scale)
                rows = []
                for text in ('vô hạn', 'no limit', ''):
                    entry = ttk.Entry(self.card, width=7, justify='right')
                    entry.pack(pady=4)
                    var = tk.StringVar(root)
                    entry.configure(textvariable=var)
                    rows.append((entry, ui_style.Placeholder(entry, var, text) if text else None))
                for state in ('normal', 'disabled'):
                    for entry, hint in rows:
                        entry.configure(state=state)
                        if hint:
                            hint.refresh()
                    frame = pixels(self.card).astype(int)
                    plain = child_pixels(frame, rows[-1][0])
                    for entry, hint in rows[:-1]:
                        shown = child_pixels(frame, entry)
                        self.assertTrue(hint.hint.winfo_ismapped())
                        for edge, line in (('top', np.s_[0]), ('bottom', np.s_[-1]), ('left', np.s_[:, 0]),
                                           ('right', np.s_[:, -1])):
                            with self.subTest(theme=theme, scale=scale, state=state, text=hint.hint.cget('text'), edge=edge):
                                self.assertEqual(np.abs(shown[line] - plain[line]).max(), 0)
                        self.assertGreater(np.abs(shown - plain).max(), 40)

    def test_dialogs_say_which_button_was_pressed(self):
        root = self.open()

        def answer(press, ask):
            seen, limit = [], time.monotonic() + 10

            def act():
                win = next((w for w in root.winfo_children() if isinstance(w, tk.Toplevel)), None)
                if win is None or not win.winfo_viewable():
                    root.after(50, act)  # still being built: the grab comes last
                    return
                buttons = [w for w in win.winfo_children()[-1].winfo_children() if isinstance(w, RoundButton)]
                focused = str(win.tk.call('focus', '-lastfor', win))
                if focused != str(buttons[0]) and time.monotonic() < limit:
                    root.after(50, act)  # Tk gives the focus only once Windows has drawn the dialog
                    return
                # Checked after the dialog closes: an error in here would leave it open for good.
                seen.extend(([b.cget('text') for b in buttons], focused, str(buttons[0]), win.winfo_reqwidth()))
                win.event_generate('<Escape>') if press is None else buttons[press].invoke()
            root.after(50, act)
            pressed = ask()
            texts, focused, first, width = seen
            self.assertEqual(focused, first)
            self.assertLessEqual(width, 520)
            return pressed, texts
        yes = lambda: ui_style.confirm(root, self.colors, 'Delete', 'All runs', 'Delete', 'Cancel')
        self.assertEqual([answer(press, yes) for press in (1, 0, None)],
                         [(done, ['Cancel', 'Delete']) for done in (True, False, False)])
        for lang, close in (('en', 'Close'), ('vi', 'Đóng')):
            for press in (0, None):
                self.assertEqual(answer(press, lambda: ui_style.show_help(root, self.colors, 'Options', 'word ' * 200, lang)),
                                 (None, [close]))
        message_box.setup(root, lambda: (self.colors, lang[0]))
        self.addCleanup(message_box.setup, None, None)
        for code, words in (('en', ['Cancel', 'OK', 'No', 'Yes']), ('vi', ['Huỷ', 'OK', 'Không', 'Có'])):
            lang = [code]
            for ask, names in ((message_box.askokcancel, words[:2]), (message_box.askyesno, words[2:])):
                self.assertEqual([answer(press, lambda: ask('Title', 'Text')) for press in (1, 0, None)],
                                 [(done, names) for done in (True, False, False)])
            for show in (message_box.showerror, message_box.showwarning, message_box.showinfo):
                self.assertEqual(answer(0, lambda: show('Title', 'Text')), (None, ['OK']))

    def test_message_box_over_a_hidden_window(self):
        root = self.open()
        message_box.setup(root, lambda: (self.colors, 'en'))
        self.addCleanup(message_box.setup, None, None)
        root.withdraw()
        seen = []

        def act():
            win = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
            seen.append((win.winfo_viewable(), str(win.wm_transient())))
            win.event_generate('<Escape>')
        root.after(300, act)
        self.assertFalse(message_box.askyesno('Title', 'Text'))
        self.assertEqual(seen, [(1, '')])

    def test_message_box_blocks_only_its_owner(self):
        root = self.open()
        message_box.setup(root, lambda: (self.colors, 'en'))
        self.addCleanup(message_box.setup, None, None)
        tracker = tk.Toplevel(root)
        tracker.wait_visibility()
        enabled = lambda: tuple(ctypes.windll.user32.IsWindowEnabled(ui_style._outer_window(w)) for w in (root, tracker))
        for end in (lambda win: win.event_generate('<Escape>'), lambda win: win.destroy()):
            seen = []

            def act():
                win = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel) and w is not tracker)
                seen.append((enabled(), root.grab_current()))
                end(win)
            root.after(300, act)
            self.assertFalse(message_box.askyesno('Title', 'Text'))
            self.assertEqual((seen, enabled()), ([((0, 1), None)], (1, 1)))

    def test_message_box_falls_back_to_windows(self):
        message_box.setup(None, None)
        with mock.patch('tkinter.messagebox.askyesno', return_value=True) as ask:
            self.assertTrue(message_box.askyesno('Title', 'Text'))
        ask.assert_called_once_with('Title', 'Text')

    def test_message_box_gives_the_grab_back(self):
        root = self.open()
        message_box.setup(root, lambda: (self.colors, 'en'))
        self.addCleanup(message_box.setup, None, None)
        form = tk.Toplevel(root)
        form.wait_visibility()
        form.grab_set()
        root.after(300, lambda: next(w for w in form.winfo_children() if isinstance(w, tk.Toplevel)).destroy())
        message_box.showerror('Title', 'Text', parent=form)
        self.assertEqual(root.grab_current(), form)

    def test_no_limit_text_hides_while_typing(self):
        root = self.open()
        var = tk.StringVar(root)
        entry = ttk.Entry(self.card, textvariable=var)
        entry.pack()
        hint = ui_style.Placeholder(entry, var, 'no limit')
        root.update()
        self.assertTrue(hint.hint.winfo_ismapped())
        entry.focus_get = lambda: entry
        entry.event_generate('<FocusIn>')
        root.update()
        self.assertFalse(hint.hint.winfo_ismapped())

    def test_buttons_keep_their_corner_at_every_height(self):
        """An image smaller than its two borders hangs Tk, and a radius over half the height cuts the corners."""
        for scale in SCALES:
            self.open('dark', scale)
            c, radii = self.colors, self.skin.button_radii()
            buttons = {}
            for name in self.skin.BUTTONS:
                style = f'{name}TButton'
                button = ttk.Button(self.card, text='Start game', style=style)
                if style == 'Picture.TButton':
                    size = self.skin.px(ui_style.PICTURE_ICON)
                    picture = tk.PhotoImage(master=self.card, width=size, height=size)
                    button.configure(image=picture, compound='left')
                button.pack(pady=4)
                buttons[style] = (button, radii[name])
            frame = pixels(self.card)
            for style, (button, r) in buttons.items():
                with self.subTest(scale=scale, style=style):
                    half = button.winfo_height() // 2
                    self.assertEqual(r, self.skin.px(ui_style.CORNERS['action' if style.startswith('Big.') else 'control']))
                    self.assertLess(r, half)
                    image = child_pixels(frame, button)
                    back = str(self.skin.style.lookup(style, 'background'))
                    corner = [('#%02x%02x%02x' % tuple(image[y, x])) for y in (0, -1) for x in (0, -1)]
                    self.assertEqual(corner, [back] * 4)
                    self.assertNotEqual('#%02x%02x%02x' % tuple(image[r, 1]), back)
            with self.subTest(scale=scale, style='Icon.TButton'):
                icon = ttk.Button(self.card, image=self.skin.images['icon_bug'], style='Icon.TButton')
                self.assertLess(radii['Icon.'], min(icon.winfo_reqheight(), icon.winfo_reqwidth()) // 2)
            none = self.skin.images['none']
            self.assertGreater(min(none.width(), none.height()), 2 * max(radii.values()))
            self.assertEqual(self.image_color('Accent.btn', 100, 8), c['gold'])

    def test_joined_choice_keeps_the_round_corners_of_its_track(self):
        for scale in SCALES:
            root = self.open('dark', scale)
            track = self.skin.segments(self.card)
            track.pack()
            half = ttk.Radiobutton(track, text='Emulator', style='Seg.TRadiobutton')
            half.pack()
            root.update()
            r, shown = self.skin.px(ui_style.CORNERS['control']), pixels(track)
            half.state(['selected'])
            selected = pixels(track)
            x = half.winfo_x() + half.winfo_width() // 2
            with self.subTest(scale=scale, selected=True):
                self.assertEqual('#%02x%02x%02x' % tuple(selected[self.skin.px(2), x]),
                                 self.colors['accent'])
            half.state(['!selected'])
            track.configure(width=track.winfo_width(), height=track.winfo_height())
            track.pack_propagate(False)
            half.pack_forget()
            root.update()
            with self.subTest(scale=scale):
                np.testing.assert_allclose(shown[:r, :r].astype(int), pixels(track)[:r, :r], atol=8)

    def test_unticked_borders_match_number_field(self):
        for theme in THEMES:
            for scale in SCALES:
                self.open(theme, scale)
                px, card = self.skin.px, self.colors['card']
                field = self.image_color('field', 100, 0)
                for name, x, y in (('cb_off', px(8), 0), ('cb_off', 0, px(8)), ('sw_off', px(15), 0)):
                    with self.subTest(theme=theme, scale=scale, image=name, x=x, y=y):
                        self.assertEqual(self.image_color(name, x, y), field)
                        self.assertGreaterEqual(contrast(self.image_color(name, x, y), card), 3.0)
                self.assertNotEqual(self.image_color('cb_off', px(8), 1), field)
                self.assertEqual(self.image_color('cb_off', px(8), 1), card)

    def test_content_of_a_pane_leaves_its_round_corners(self):
        for theme in THEMES:
            for scale in SCALES:
                with self.subTest(theme=theme, scale=scale):
                    root, c = self.open(theme, scale), self.colors
                    self.card.destroy()
                    pane = self.skin.pane(root)
                    pane.pack()
                    tk.Frame(pane, bg='#ff0000', width=120, height=60).pack()
                    image = pixels(pane)
                    h, w = image.shape[:2]
                    seen = ['#%02x%02x%02x' % tuple(image[y, x]) for y, x in ((0, 0), (0, w - 1), (h - 1, 0), (h - 1, w - 1))]
                    self.assertEqual(seen, [c['bg']] * 4)
                    self.assertEqual('#%02x%02x%02x' % tuple(image[0, w // 2]), c['card_line'])
                    pad = self.skin.px(ui_style.PANE_PAD)
                    self.assertEqual('#%02x%02x%02x' % tuple(image[pad, pad]), '#ff0000')
                    bend = [tuple(image[i, i]) for i in range(pad)]
                    self.assertNotIn((255, 0, 0), bend)
                    root.withdraw()

    def test_scrollbar_shows_only_when_something_scrolls(self):
        for theme in THEMES:
            root = self.open(theme)
            box = tk.Text(self.card, height=6, width=20, bg=self.colors['panel'])
            bar = ttk.Scrollbar(self.card, orient='vertical', command=box.yview)
            calls = []
            box.configure(yscrollcommand=lambda *a: (calls.append(a), bar.set(*a)))
            bar.pack(side='right', fill='y')
            box.pack(side='left')
            seen = []
            for lines in (2, 40, 2):
                box.delete('1.0', 'end')
                box.insert('1.0', '\n'.join('line' for _ in range(lines)))
                middle = pixels(bar)[4:-4, 1:-1].astype(int)
                seen.append((int(np.ptp(middle, axis=(0, 1)).max()) > 40, (bar.winfo_width(), box.winfo_width())))
            settled = len(calls)
            for _ in range(5):
                root.update()
            with self.subTest(theme=theme):
                self.assertEqual([shown for shown, _ in seen], [False, True, False])
                self.assertEqual(len({sizes for _, sizes in seen}), 1)
                self.assertEqual(len(calls), settled)

    def test_progress_bar_fills_its_whole_width(self):
        for theme in THEMES:
            for scale in SCALES:
                root = self.open(theme, scale)
                width = self.skin.px(760)
                root.geometry(f'{width}x60')
                bar = ttk.Progressbar(self.card, mode='determinate', maximum=1.0, style='Run.Horizontal.TProgressbar')
                bar.pack(fill='x')
                accent = np.array(root.winfo_rgb(self.colors['accent'])) // 257
                for value in (0.25, 0.75, 1.0):
                    bar.configure(value=value)
                    near = np.abs(pixels(bar).astype(int) - accent).sum(axis=2) < 24
                    with self.subTest(theme=theme, scale=scale, value=value):
                        self.assertAlmostEqual(near.sum(axis=1).max() / bar.winfo_width(), value, delta=0.02)

    def test_missing_number_uses_muted_colour(self):
        for theme in THEMES:
            self.open(theme)
            style, c = self.skin.style, self.colors
            style.configure('CardValue.TLabel', background=c['card'], foreground=c['fg'], font=('Segoe UI', -20))
            label = ttk.Label(self.card)
            got = []
            for text in (NO_DATA, '0', NO_DATA):
                ui_style.show_value(label, text)
                name = str(label.cget('style'))
                got.append((label.cget('text'), style.lookup(name, 'foreground')))
                self.assertEqual((style.lookup(name, 'background'), str(style.lookup(name, 'font'))),
                                 (c['card'], str(style.lookup('CardValue.TLabel', 'font'))))
            with self.subTest(theme=theme):
                self.assertEqual(got, [(NO_DATA, c['muted']), ('0', c['fg']), (NO_DATA, c['muted'])])

    def test_estimate_label_raises_approx_without_growing_row(self):
        root = self.open('dark')
        img = tk.PhotoImage(master=root, width=10, height=16)
        est = ui_style.EstimateLabel(self.card, self.skin, text_style='Card.TLabel', image=img)
        est.pack()
        est.configure(text='≈80M')
        root.update()
        self.assertEqual(est.cget('text'), '≈80M')
        self.assertEqual(est['compound'], 'left')
        self.assertTrue(est._approx_box.winfo_manager())
        self.assertEqual(est._approx.winfo_y(), -self.skin.px(2))
        self.assertEqual(est.winfo_reqheight(), max(est._value.winfo_reqheight(), est._icon.winfo_reqheight()))
        self.assertEqual(est._icon.winfo_width(), img.width())
        self.assertEqual(est._approx_box.winfo_x() - (est._icon.winfo_x() + est._icon.winfo_width()),
                         self.skin.px(4))
        est.configure(text='1M')
        root.update()
        self.assertFalse(est._approx_box.winfo_manager())
        self.assertEqual(est._value.winfo_x() - (est._icon.winfo_x() + est._icon.winfo_width()),
                         self.skin.px(4))
        est.state(['disabled'])
        for widget in (est._icon, est._approx, est._value):
            self.assertTrue(widget.instate(['disabled']))
        ui_style.Tip(est, '= 80')

    def test_tooltip_follows_active_theme(self):
        for theme in ('light', 'dark'):
            self.open(theme)
            tip = ui_style.Tip(self.card, 'Tooltip text')
            tip._show()
            try:
                label = tip.win.winfo_children()[0]
                with self.subTest(theme=theme):
                    self.assertEqual(label.cget('bg'), ui_style.PALETTES[theme]['tip_bg'])
                    self.assertEqual(label.cget('fg'), ui_style.PALETTES[theme]['tip_fg'])
            finally:
                tip._hide()
            self.assertIsNone(tip.win)

    def test_treeview_focus_does_not_draw_clam_border(self):
        for theme in THEMES:
            root = self.open(theme)
            style, c = self.skin.style, self.colors
            style.configure('Treeview', background=c['panel'], fieldbackground=c['panel'], foreground=c['fg'],
                            bordercolor=c['panel'], lightcolor=c['panel'], darkcolor=c['panel'])
            tv = ttk.Treeview(self.card, columns=('a',), show='headings', height=3)
            tv.pack(fill='both', expand=True)
            tv.focus_force()
            root.update()
            img = pixels(tv)
            h, w = img.shape[:2]
            edges = ['#%02x%02x%02x' % tuple(img[y, x])
                     for y, x in ((0, w // 2), (h // 2, 0), (h // 2, w - 1), (h - 1, w // 2))]
            with self.subTest(theme=theme):
                self.assertEqual(edges, [c['panel']] * 4)

    def test_ghost_log_buttons_style_and_disabled_state(self):
        for theme in THEMES:
            root = self.open(theme)
            style, c = self.skin.style, self.colors
            self.assertEqual(style.lookup('PaneLine.TFrame', 'background'), c['card_line'])
            frame = ttk.Frame(self.card, style='Log.TFrame')
            frame.pack(padx=4, pady=4)
            ghost = ttk.Button(frame, text='Report', style='Ghost.Log.TButton')
            danger = ttk.Button(frame, text='Delete', style='DangerGhost.Log.TButton')
            ghost.pack(side='left', padx=2)
            danger.pack(side='left', padx=2)
            root.update()
            for btn in (ghost, danger):
                img = pixels(btn)
                h, w = img.shape[:2]
                edges = ['#%02x%02x%02x' % tuple(img[y, x])
                         for y, x in ((0, w // 2), (h // 2, 0), (h // 2, w - 1), (h - 1, w // 2))]
                with self.subTest(theme=theme, style=str(btn.cget('style'))):
                    self.assertEqual(edges, [c['panel']] * 4)
            self.assertEqual(style.lookup('DangerGhost.Log.TButton', 'foreground', ('!disabled',)), c['bad'])
            self.assertEqual(style.lookup('DangerGhost.Log.TButton', 'foreground', ('disabled',)), c['disabled'])
            self.assertEqual(style.lookup('Ghost.Log.TButton', 'foreground', ('disabled',)), c['disabled'])
            self.assertEqual(style.lookup('Ghost.Card.TButton', 'background'), c['card'])
            self.assertEqual(style.lookup('Ghost.Card.TButton', 'foreground', ('!disabled',)), c['muted'])
            self.assertGreaterEqual(contrast(c['muted'], c['card']), 4.5)
            self.assertEqual(style.lookup('Ghost.Card.TButton', 'foreground', ('active',)), c['fg'])
            self.assertEqual(style.lookup('Ghost.Card.TButton', 'foreground', ('pressed',)), c['fg'])
            self.assertEqual(style.lookup('Ghost.Card.TButton', 'foreground', ('disabled',)), c['disabled'])

    def test_skin_disk_cache_matches_drawn_and_skips_cv2(self):
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(ui_style.tempfile, 'gettempdir', return_value=tmp):
                self.open('dark', 100)
                first = dict(self.skin._drawn[tuple(sorted(self.colors.items()))])
                self.assertTrue(first)
                root2 = tk.Tk()
                root2.withdraw()
                style2 = ttk.Style(root2)
                style2.theme_use('clam')
                skin2 = ui_style.Skin(root2, style2)
                with mock.patch.object(ui_style, '_ensure_draw', side_effect=AssertionError('should hit disk cache')):
                    skin2.apply(self.colors)
                second = skin2._drawn[tuple(sorted(self.colors.items()))]
                self.assertEqual(first, second)
                self.assertEqual(skin2.radii, self.skin.radii)
                root2.destroy()

    def test_theme_transition_rapid_calls_cancel_and_clean_overlay(self):
        from unittest import mock
        root = self.open('dark', 100)
        root.deiconify()
        root.geometry('240x160+40+40')
        root.update()
        before_alpha = float(root.attributes('-alpha'))
        applied = []
        with mock.patch.object(ui_style, 'animations_enabled', return_value=True):
            for theme in ('light', 'dark', 'light', 'dark', 'light'):
                ui_style.theme_transition(root, lambda th=theme: applied.append(th), duration_ms=60)
            self.assertEqual(applied, ['light', 'dark', 'light', 'dark', 'light'])
            self.assertEqual(float(root.attributes('-alpha')), before_alpha)
            overlay = getattr(root, '_theme_overlay', None)
            self.assertIsNotNone(overlay)
            deadline = time.time() + 1.0
            while getattr(root, '_theme_overlay', None) is not None and time.time() < deadline:
                root.update()
                time.sleep(0.01)
            self.assertIsNone(getattr(root, '_theme_overlay', None))
            self.assertEqual(getattr(root, '_theme_fade_jobs', ()), ())


if __name__ == '__main__':
    unittest.main()
