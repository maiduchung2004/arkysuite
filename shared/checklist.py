"""Daily and weekly Epic Seven tasks and reminders."""

import tkinter as tk
import types
from datetime import datetime, timedelta, timezone

import report
from flat_menu import FlatMenu
from report import FONT, mix
from rounded import RoundBox


SERVERS = {'Asia': -6, 'Korea': -6, 'Japan': -6, 'Europe': 3, 'Global': 10, 'Foundry': 10}
TASKS = {
    'daily': {
        'missions': ('Claim daily mission rewards', 'Nhận thưởng nhiệm vụ hằng ngày'),
        'sanctuary': ('Collect Sanctuary rewards', 'Thu phần thưởng Thánh Địa'),
        'arena': ('Use Arena flags', 'Dùng cờ Arena'),
        'guild': ('Check in and send guild aid', 'Điểm danh và hỗ trợ bang hội'),
    },
    'weekly': {
        'rewards': ('Claim weekly mission rewards', 'Nhận thưởng nhiệm vụ hằng tuần'),
        'shop': ('Check weekly shop stock', 'Kiểm tra vật phẩm giới hạn tuần trong cửa hàng'),
    },
}
LABELS = {
    'title': ('Checklist', 'Danh sách việc cần làm'),
    'server': ('Server', 'Máy chủ'),
    'select': ('Select a server', 'Chọn máy chủ'),
    'enable': ('Remind me in the last 2 hours before reset', 'Nhắc tôi trong 2 giờ cuối trước khi reset'),
    'daily': ('Daily', 'Hằng ngày'),
    'weekly': ('Weekly', 'Hằng tuần'),
    'reset': ('Next reset at {time}', 'Reset lúc {time}'),
    'alert': ('Arky’s checklist', 'Arky nhắc việc'),
    'more': (' and {count} more', ' và {count} việc khác'),
}


def period(server, cycle, now):
    offset = timedelta(hours=SERVERS[server])
    game_date = (now - offset).date()
    days = 1
    if cycle == 'weekly':
        game_date -= timedelta(days=game_date.weekday())
        days = 7
    reset = datetime.combine(game_date, datetime.min.time(), timezone.utc) + offset + timedelta(days=days)
    return game_date.isoformat(), reset


class Checklist:
    def __init__(self, root, config, save, notify, language, colors):
        self.root, self.config, self.save, self.notify, self.language, self.colors = root, config, save, notify, language, colors
        self.window = None
        self.display = None
        self.tick()

    def text(self, options, **values):
        return options[self.language() == 'vi'].format(**values)

    def status(self, cycle, key):
        server = self.config['server']
        history = self.config['progress'].setdefault(server, {})
        state = history.get(cycle)
        if not isinstance(state, dict) or state.get('period') != key or not isinstance(state.get('done'), list):
            state = history[cycle] = {'period': key, 'done': [], 'reminded': False}
        return state

    def tick(self):
        self.job = self.root.after(30_000, self.tick)
        server = self.config['server']
        if server not in SERVERS:
            return
        now = datetime.now(timezone.utc)
        cycles = {cycle: period(server, cycle, now) for cycle in TASKS}
        display = (server, self.language(), tuple(key for key, _ in cycles.values()))
        if self.window and self.display != display:
            self.render()
        if not self.config['enabled']:
            return
        pending, states = [], []
        for cycle, (key, reset) in cycles.items():
            if reset - now > timedelta(hours=2):
                continue
            state = self.status(cycle, key)
            missing = [self.text(label) for task, label in TASKS[cycle].items() if task not in state['done']]
            if missing and not state.get('reminded'):
                pending.extend(missing)
                states.append(state)
        if pending:
            body = ', '.join(pending[:3])
            if len(pending) > 3:
                body += self.text(LABELS['more'], count=len(pending) - 3)
            if self.notify(self.text(LABELS['alert']), body):
                for state in states:
                    state['reminded'] = True
                self.save()

    def open(self):
        if not self.window:
            self.window = tk.Toplevel(self.root)
            self.window.resizable(False, False)
            self.window.protocol('WM_DELETE_WINDOW', self.close_window)
        self.render()
        self.window.lift()
        self.window.focus_set()

    def repaint(self):
        if self.window:
            self.render()

    def render(self):
        c, server, scale = self.colors(), self.config['server'], self.root.winfo_fpixels('1i') / 96

        def px(n):
            return max(1, round(n * scale))
        self.window.title(self.text(LABELS['title']))
        self.window.configure(bg=c['bg'])
        for child in self.window.winfo_children():
            child.destroy()
        page = tk.Frame(self.window, bg=c['bg'], padx=px(20), pady=px(16))
        page.pack(fill='both', expand=True)
        look = types.SimpleNamespace(c=c, px=px, inner=px(360), on_accent=c['accent_fg'], widgets={})
        in_box = types.SimpleNamespace(**{**vars(look), 'c': {**c, 'bg': c['panel']}})
        row = tk.Frame(page, bg=c['bg'])
        row.pack(fill='x')
        tk.Label(row, text=self.text(LABELS['server']), bg=c['bg'], fg=c['fg'], font=(FONT, 10)).pack(side='left')
        self.server_button = report._round_button(look, row, 'server', f"{server or self.text(LABELS['select'])}  \u25be", self.server_menu, False)
        self.server_button.pack(side='right')
        for key, step in (('<Up>', -1), ('<Down>', 1)):
            self.server_button.bind(key, lambda _event, step=step: self.step_server(step))
        self.display = None
        if server:
            self.render_tasks(page, look, in_box)
        report.title_bar(self.window, c)

    def render_tasks(self, page, look, in_box):
        c, px, server = look.c, look.px, self.config['server']
        self.enabled = tk.BooleanVar(self.window, self.config['enabled'])
        self.enabled.trace_add('write', lambda *_args: self.toggle())
        report._Check(look, page, self.text(LABELS['enable']), self.enabled).frame.pack(fill='x', pady=(px(12), 0))
        now, keys, self.checks = datetime.now(timezone.utc), [], []
        for cycle, tasks in TASKS.items():
            key, reset = period(server, cycle, now)
            keys.append(key)
            state = self.status(cycle, key)
            box = RoundBox(page, c['bg'], c['panel'], c['border'], px)
            box.pack(fill='x', pady=(px(12), 0))
            section = tk.Frame(box, bg=c['panel'])
            section.pack(fill='x', padx=px(12), pady=px(10))
            tk.Label(section, text=self.text(LABELS[cycle]), bg=c['panel'], fg=c['fg'], font=(FONT + ' Semibold', 10)).pack(anchor='w')
            tk.Label(section, text=self.text(LABELS['reset'], time=reset.astimezone().strftime('%d/%m %H:%M')), bg=c['panel'],
                     fg=c['muted'], font=(FONT, 9)).pack(anchor='w', pady=(0, px(4)))
            for task, label in tasks.items():
                checked = tk.BooleanVar(self.window, task in state['done'])
                self.checks.append(checked)
                checked.trace_add('write', lambda *_args, c=cycle, k=key, t=task, v=checked: self.window.after_idle(self.mark, c, k, t, v.get()))
                report._Check(in_box, section, self.text(label), checked).frame.pack(fill='x', pady=(px(2), 0))
        self.display = (server, self.language(), tuple(keys))

    def server_menu(self):
        c, button = self.colors(), self.server_button
        chosen = tk.StringVar(self.window, self.config['server'])
        menu = FlatMenu(self.window, tearoff=0, bd=0, bg=c['panel'], fg=c['fg'], activebackground=c['hover'], activeforeground=c['fg'],
                        selectcolor=c['fg'], border=mix(c['panel'], c['fg'], 0.28))
        for server in SERVERS:
            menu.add_radiobutton(label=server, variable=chosen, value=server, command=lambda server=server: self.select_server(server))
        menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())

    def step_server(self, step):
        servers = list(SERVERS)
        now = servers.index(self.config['server']) if self.config['server'] else -step
        self.select_server(servers[(now + step) % len(servers)])
        self.server_button.focus_set()

    def select_server(self, server):
        self.config['server'] = server
        self.save()
        self.render()

    def toggle(self):
        self.config['enabled'] = self.enabled.get()
        self.save()

    def mark(self, cycle, key, task, checked):
        current, _ = period(self.config['server'], cycle, datetime.now(timezone.utc))
        if current != key:
            self.render()
            return
        state = self.status(cycle, key)
        done = set(state['done']) & TASKS[cycle].keys()
        if checked:
            done.add(task)
        else:
            done.discard(task)
        state['done'] = sorted(done)
        self.save()

    def close_window(self):
        self.window.destroy()
        self.window = None

    def close(self):
        self.root.after_cancel(self.job)
