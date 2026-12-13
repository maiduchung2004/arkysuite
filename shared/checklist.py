"""Daily and weekly Epic Seven tasks and reminders."""

import tkinter as tk
from datetime import datetime, timedelta, timezone
from tkinter import ttk


# UTC offset of the reset from the start of the corresponding in-game date.
# Korea/Asia/Japan 18:00 UTC the day before, Europe 03:00 UTC, Global and Foundry 10:00 UTC (Foundry confirmed in game,
# 12/12/2026). Sources: TinusTK/epicsevenbot README, epic7db.com news, epicsevensteam.com/updates.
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
    def __init__(self, root, config, save, notify, language):
        self.root, self.config, self.save, self.notify, self.language = root, config, save, notify, language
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

    def render(self):
        server = self.config['server']
        self.window.title(self.text(LABELS['title']))
        for child in self.window.winfo_children():
            child.destroy()
        panel = ttk.Frame(self.window, padding=16)
        panel.pack(fill='both', expand=True)
        ttk.Label(panel, text=self.text(LABELS['server'])).grid(row=0, column=0, sticky='w', padx=(0, 12))
        choice = ttk.Combobox(panel, values=list(SERVERS), state='readonly', width=22)
        choice.set(server or self.text(LABELS['select']))
        choice.grid(row=0, column=1, sticky='ew')
        choice.bind('<<ComboboxSelected>>', lambda _event: self.select_server(choice.get()))
        if not server:
            self.display = None
            return
        self.enabled = tk.BooleanVar(self.window, self.config['enabled'])
        ttk.Checkbutton(panel, text=self.text(LABELS['enable']), variable=self.enabled,
                        command=self.toggle).grid(row=1, columnspan=2, sticky='w', pady=(10, 0))
        now = datetime.now(timezone.utc)
        keys = []
        self.checks = []
        for row, (cycle, tasks) in enumerate(TASKS.items(), 2):
            key, reset = period(server, cycle, now)
            keys.append(key)
            state = self.status(cycle, key)
            section = ttk.LabelFrame(panel, text=self.text(LABELS[cycle]), padding=8)
            section.grid(row=row, columnspan=2, sticky='ew', pady=(10, 0))
            ttk.Label(section, text=self.text(LABELS['reset'], time=reset.astimezone().strftime('%d/%m %H:%M'))).pack(anchor='w')
            for task, label in tasks.items():
                checked = tk.BooleanVar(self.window, task in state['done'])
                self.checks.append(checked)
                ttk.Checkbutton(section, text=self.text(label), variable=checked,
                                command=lambda c=cycle, k=key, t=task, v=checked: self.mark(c, k, t, v.get())).pack(anchor='w')
        self.display = (server, self.language(), tuple(keys))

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
