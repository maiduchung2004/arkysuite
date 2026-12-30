"""NPC Challenge and Battle run policy. Only verified observations can authorize taps."""

from dataclasses import dataclass
import random

MODES = ('npc', 'battle')
ALL_SLOTS = (0, 1, 2)
NPC_SLOT = 2
FLAGS_PER_PURCHASE = 5
SKYSTONE_PER_PURCHASE = 30
GOLD_PER_REFRESH = 5000
MAX_COOLDOWN_WAIT = 600.0
UNVERIFIED_HERO_LIMIT = 3
FILTER_MODES = ('pick', 'avoid')
MAX_FILTER_HEROES = 4


@dataclass(frozen=True)
class Options:
    max_battles: int | None
    max_seconds: float | None
    max_losses: int | None = 3
    quick_battle: bool = False
    buy_flag_skystone: bool = False
    max_flag_skystone: int | None = 1
    mode: str = 'npc'
    allowed_slots: tuple[int, ...] = ALL_SLOTS
    buy_refresh_gold: bool = False
    max_refresh_gold: int | None = 1
    keep_streak: bool = False
    filter_mode: str = 'pick'
    filter_heroes: tuple[str, ...] = ()
    filter_min: int = 1

    def __post_init__(self):
        limits = (self.max_battles, self.max_seconds, self.max_losses)
        if (any(n is not None and n <= 0 for n in limits)
                or (self.max_flag_skystone is not None and self.max_flag_skystone < 0)
                or (self.max_refresh_gold is not None and self.max_refresh_gold < 0)):
            raise ValueError('invalid Arena limits')
        if self.mode not in MODES:
            raise ValueError('invalid Arena mode')
        if (not self.allowed_slots or any(slot not in ALL_SLOTS for slot in self.allowed_slots)
                or len(set(self.allowed_slots)) != len(self.allowed_slots)):
            raise ValueError('invalid opponent slots')
        if self.filter_mode not in FILTER_MODES:
            raise ValueError('invalid filter mode')
        if (len(self.filter_heroes) > MAX_FILTER_HEROES
                or len(set(self.filter_heroes)) != len(self.filter_heroes)):
            raise ValueError('invalid filter heroes')
        max_min = max(1, len(self.filter_heroes))
        if not (1 <= self.filter_min <= max_min):
            raise ValueError('invalid filter minimum')


@dataclass(frozen=True)
class Observation:
    screen: str
    targets: dict[str, tuple[int, int]]
    flags: int | None = None
    skystone: int | None = None
    price: int | None = None
    lost_slots: frozenset[int] = frozenset()
    selected_slot: int | None = None
    gold: int | None = None
    refresh_cost: int | None = None
    remaining_refreshes: int | None = None
    break_streak: bool = False
    cooldown_minutes: int | None = None
    refresh_exhausted: bool = False


@dataclass(frozen=True)
class Action:
    name: str
    point: tuple[int, int]


class ArenaRun:
    """Call advance once per fresh frame, then send a returned action at most once."""

    RESULTS = {'victory', 'quick_victory', 'defeat'}
    NPC_TEAM = {'npc_team_ready', 'npc_team_quick'}
    BATTLE_TEAM = {'battle_team_ready', 'battle_team_quick'}
    OPPONENTS = {'opponents', 'opponents_selected', 'opponents_retry'}

    def __init__(self, options, started, *, choose=random.choice):
        self.options = options
        self.started = started
        self.choose = choose
        self.pending = None
        self.sent_screen = None
        self.sent_at = started
        self.seen_at = started
        self.screen = None
        self.battles = self.wins = self.losses = self.loss_streak = self.purchases = 0
        self.free_refreshes = 0
        self.gold_refreshes = 0
        self.gold_spent = 0
        self.quick_enabled = options.quick_battle
        self.lost_slots = set()
        self.last_board_lost = frozenset()
        self.target_slot = None
        self.activity = False
        self.stop_reason = None
        self.balance_before_buy = None
        self.last_gold = None
        self.gold_before_refresh = None
        self.requested_paid_refresh = False
        self.gold_refresh_declined = False
        self.waiting_cooldown_until = None
        self.unverified_boards = 0
        self.board_unverified_counted = False
        self.bypass_filter_once = False
        self.stop_after_cancel = None
        self.select_attempts = 0
        self.connection_since = None
        self.connection_seen = None
        self.connection_tap = None
        self.repeat_attempts = 0

    @property
    def refreshes(self):
        return self.free_refreshes + self.gold_refreshes

    def _team_screens(self):
        return self.BATTLE_TEAM if self.options.mode == 'battle' else self.NPC_TEAM

    def _allowed_non_lost(self, frame):
        blocked = self.lost_slots | frame.lost_slots
        return [slot for slot in sorted(self.options.allowed_slots) if slot not in blocked]

    def _has_non_lost_slot(self):
        blocked = self.lost_slots | self.last_board_lost
        return any(slot not in blocked for slot in self.options.allowed_slots)

    def _choose_slot(self, frame, filter_result=None):
        allowed = self._allowed_non_lost(frame)
        if filter_result is not None and not self.bypass_filter_once:
            allowed_set = set(allowed)
            eligible = [slot for slot in sorted(filter_result.eligible_slots) if slot in allowed_set]
        else:
            eligible = allowed
        if not eligible:
            return None
        return eligible[0] if len(eligible) == 1 else self.choose(eligible)

    def _reset_board_state(self):
        self.lost_slots.clear()
        self.target_slot = None
        self.board_unverified_counted = False
        self.gold_refresh_declined = False
        self.waiting_cooldown_until = None
        self.bypass_filter_once = False

    def stop(self, reason):
        self.stop_reason = reason
        return None

    def send(self, frame, name, now):
        point = frame.targets.get(name)
        if point is None:
            return self.stop('UNVERIFIED_TARGET')
        self.pending = name
        self.sent_screen = frame.screen
        self.sent_at = now
        self.repeat_attempts = 1
        return Action(name, point)

    def count_result(self, screen):
        self.battles += 1
        self.activity = True
        if screen == 'defeat':
            self.losses += 1
            self.loss_streak += 1
            if self.options.mode == 'battle' and self.target_slot is not None:
                self.lost_slots.add(self.target_slot)
        else:
            self.wins += 1
            self.loss_streak = 0
            if self.options.mode == 'battle':
                self.lost_slots.clear()
        self.target_slot = None

    def advance(self, frame, now, *, stopped=False, filter_result=None):
        if self.stop_reason:
            return None
        if stopped:
            return self.stop('STOPPED')
        if self.options.max_seconds is not None and now - self.started >= self.options.max_seconds:
            return self.stop('TIME_LIMIT')
        screen = frame.screen
        previous_screen = self.screen
        if screen != self.screen:
            self.screen = screen
            self.seen_at = now
        if screen in self.OPPONENTS:
            self.last_board_lost = frame.lost_slots
            if frame.gold is not None:
                self.last_gold = frame.gold
        if screen in ('date_changed', 'unassigned_hero'):
            return self.stop(screen.upper())
        if screen == 'connection_lost':
            return self._connection_retry(frame, now, previous_screen)
        if self.connection_seen is not None and now - self.connection_seen >= 15 and screen != 'covered':
            self.connection_since = self.connection_seen = self.connection_tap = None
        if screen == 'purchase_quick_match' and self.pending not in ('quick_match', 'cancel_quick_match'):
            return self.stop('UNEXPECTED_POPUP')
        if screen == 'popup_refresh_paid' and (
                not self.requested_paid_refresh
                and self.pending not in ('refresh_paid', 'confirm_refresh_paid', 'cancel_refresh')):
            return self.stop('UNEXPECTED_POPUP')
        if self.pending:
            return self._resolve(frame, now, filter_result=filter_result)
        if screen == 'promotion_reward':
            return self.send(frame, 'close_promotion', now)
        if screen == 'rank_up':
            return self.send(frame, 'confirm_rank_up', now)
        if screen in self.RESULTS:
            return self.stop('UNEXPECTED_RESULT')
        if screen in self.NPC_TEAM or screen in self.BATTLE_TEAM:
            return self.stop('UNVERIFIED_TEAM_ENTRY')
        if self.options.mode == 'npc':
            if screen == 'npc_selected' and frame.selected_slot == NPC_SLOT:
                return self.send(frame, 'challenge', now)
            if screen in ('npc_list', 'npc_selected'):
                self.select_attempts = 1
                return self.send(frame, 'select_npc', now)
        elif screen in self.OPPONENTS:
            return self._pick_opponent(frame, now, filter_result=filter_result)
        if now - self.seen_at >= (15 if screen == 'covered' else 30):
            return self.stop('COVERED_LIMIT' if screen == 'covered' else 'UNKNOWN_LIMIT')
        return None

    def _pick_opponent(self, frame, now, filter_result=None):
        if filter_result is not None and not self.bypass_filter_once:
            if filter_result.has_unconfirmed:
                if not self.board_unverified_counted:
                    self.board_unverified_counted = True
                    self.unverified_boards += 1
                    if self.unverified_boards >= UNVERIFIED_HERO_LIMIT:
                        return self.stop('UNVERIFIED_HEROES')
            else:
                self.unverified_boards = 0
                self.board_unverified_counted = False
        slot = self._choose_slot(frame, filter_result=filter_result)
        if slot is not None:
            self.waiting_cooldown_until = None
            self.gold_refresh_declined = False
            self.bypass_filter_once = False
            self.target_slot = slot
            if frame.screen == 'opponents_selected' and frame.selected_slot == slot and 'challenge' in frame.targets:
                return self.send(frame, 'challenge', now)
            self.select_attempts = 1
            return self.send(frame, f'slot_{slot}', now)
        self.target_slot = None
        if frame.refresh_exhausted:
            return self.stop('NO_OPPONENT')
        if 'refresh_free' in frame.targets:
            self.waiting_cooldown_until = None
            self.gold_refresh_declined = False
            return self.send(frame, 'refresh_free', now)
        cap = self.options.max_refresh_gold
        if ('refresh_paid' in frame.targets
                and self.options.buy_refresh_gold
                and not self.gold_refresh_declined
                and (cap is None or self.gold_refreshes < cap)):
            self.waiting_cooldown_until = None
            self.requested_paid_refresh = True
            return self.send(frame, 'refresh_paid', now)
        if self.waiting_cooldown_until is None:
            wait = (min(MAX_COOLDOWN_WAIT, max(60.0, float(frame.cooldown_minutes) * 60.0))
                    if frame.cooldown_minutes is not None else MAX_COOLDOWN_WAIT)
            self.waiting_cooldown_until = now + wait
        return None

    def _resolve(self, frame, now, filter_result=None):
        screen = frame.screen
        elapsed = now - self.sent_at
        pending = self.pending
        team_screens = self._team_screens()
        if pending == 'select_npc':
            if screen == 'npc_selected' and frame.selected_slot == NPC_SLOT:
                return self.send(frame, 'challenge', now)
            if screen in ('npc_list', 'npc_selected') and elapsed >= 3 and self.select_attempts < 3:
                self.select_attempts += 1
                return self.send(frame, pending, now)
        elif pending in ('slot_0', 'slot_1', 'slot_2'):
            if screen == 'opponents_retry' and frame.selected_slot == self.target_slot:
                if self.target_slot is not None:
                    self.lost_slots.add(self.target_slot)
                self.target_slot = None
                self.pending = None
                return self._pick_opponent(frame, now, filter_result=filter_result)
            if (screen == 'opponents_selected' and frame.selected_slot == self.target_slot
                    and self.target_slot not in frame.lost_slots):
                return self.send(frame, 'challenge', now)
            if screen in self.OPPONENTS and elapsed >= 3 and self.select_attempts < 3:
                self.select_attempts += 1
                return self.send(frame, pending, now)
        elif pending == 'refresh_free':
            if screen == 'popup_refresh_free':
                if frame.remaining_refreshes == 0:
                    return self._cancel_or_stop(frame, now, 'NO_OPPONENT')
                if (self.options.keep_streak and frame.break_streak
                        and self._has_non_lost_slot()):
                    self.bypass_filter_once = True
                    return self._cancel_or_stop(frame, now)
                return self.send(frame, 'confirm_refresh', now)
            if screen in self.OPPONENTS and elapsed >= 3:
                if 'refresh_free' not in frame.targets:
                    return self._pick_opponent(frame, now, filter_result=filter_result)
                if self.repeat_attempts == 3:
                    return self.stop('NO_ANSWER')
                point = frame.targets.get('refresh_free')
                if point is not None:
                    self.sent_at = now
                    self.repeat_attempts += 1
                    return Action('refresh_free', point)
        elif pending == 'refresh_paid':
            if screen == 'popup_refresh_paid':
                if frame.remaining_refreshes == 0:
                    return self._cancel_or_stop(frame, now, 'NO_OPPONENT')
                if (self.options.keep_streak and frame.break_streak
                        and self._has_non_lost_slot()):
                    self.bypass_filter_once = True
                    return self._cancel_or_stop(frame, now)
                return self._confirm_paid_refresh(frame, now)
            if screen in self.OPPONENTS and elapsed >= 3:
                if self.repeat_attempts == 3:
                    self.requested_paid_refresh = False
                    return self.stop('NO_ANSWER')
                point = frame.targets.get('refresh_paid')
                if point is not None:
                    self.sent_at = now
                    self.repeat_attempts += 1
                    return Action('refresh_paid', point)
        elif pending == 'confirm_refresh':
            if screen in self.OPPONENTS:
                if ('refresh_free' not in frame.targets
                        or not (set(self.options.allowed_slots) <= set(frame.lost_slots))):
                    self._reset_board_state()
                    self.free_refreshes += 1
                    self.pending = None
                    return self.advance(frame, now, filter_result=filter_result)
                if elapsed >= 9:
                    return self.stop('NO_ANSWER')
                return None
            if screen == 'popup_refresh_free' and elapsed >= 3:
                if self.repeat_attempts == 3:
                    return self.stop('NO_ANSWER')
                point = frame.targets.get('confirm_refresh')
                if point is not None:
                    self.sent_at = now
                    self.repeat_attempts += 1
                    return Action('confirm_refresh', point)
        elif pending == 'confirm_refresh_paid':
            # One-shot Gold Refresh: never retry the Confirm tap.
            if screen in self.OPPONENTS:
                self.requested_paid_refresh = False
                before_gold, cost = self.gold_before_refresh or (None, 0)
                if (frame.gold is not None and before_gold is not None and frame.gold <= before_gold - cost):
                    self.gold_refreshes += 1
                    self.gold_spent += cost
                elif 'refresh_free' not in frame.targets and before_gold is not None:
                    self.gold_refreshes += 1
                    self.gold_spent += cost
                self.gold_before_refresh = None
                self._reset_board_state()
                self.pending = None
                return self.advance(frame, now, filter_result=filter_result)
            if elapsed >= 9:
                self.requested_paid_refresh = False
                return self.stop('NO_ANSWER')
            return None
        elif pending == 'cancel_refresh':
            if screen in self.OPPONENTS:
                self.requested_paid_refresh = False
                self.pending = None
                if self.stop_after_cancel:
                    reason = self.stop_after_cancel
                    self.stop_after_cancel = None
                    return self.stop(reason)
                return self.advance(frame, now, filter_result=filter_result)
            if screen in ('popup_refresh_free', 'popup_refresh_paid') and elapsed >= 3:
                if self.repeat_attempts == 3:
                    return self.stop('NO_ANSWER')
                point = frame.targets.get('cancel_refresh')
                if point is not None:
                    self.sent_at = now
                    self.repeat_attempts += 1
                    return Action('cancel_refresh', point)
        elif pending in ('challenge', 'quick_toggle', 'buy_flags', 'cancel_quick_match'):
            if screen in team_screens:
                if pending == 'buy_flags':
                    balance, price = self.balance_before_buy
                    if frame.flags is None or frame.flags <= 0 or frame.skystone != balance - price:
                        if elapsed >= 15:
                            return self.stop('PURCHASE_UNPROVEN')
                        return None
                    self.purchases += 1
                if pending == 'quick_toggle' and screen.endswith('_quick') != self.quick_enabled:
                    if elapsed >= 9:
                        return self.stop('QUICK_MODE_UNPROVEN')
                    return None
                return self._start_battle(frame, now)
        elif pending in ('start', 'quick_match'):
            if pending == 'quick_match' and screen == 'purchase_quick_match':
                self.quick_enabled = False
                return self.send(frame, 'cancel_quick_match', now)
            if screen == 'purchase_flags':
                return self._buy_flags(frame, now)
            if pending == 'start' and screen == 'battle_auto_off':
                self.activity = True
                return self.send(frame, 'auto', now)
            if screen in self.RESULTS:
                if (screen == 'quick_victory') != (pending == 'quick_match'):
                    return self.stop('UNEXPECTED_RESULT')
                self.count_result(screen)
                return self.send(frame, 'confirm_result', now)
        elif pending == 'auto':
            if screen in ('victory', 'defeat'):
                self.count_result(screen)
                return self.send(frame, 'confirm_result', now)
            if screen == 'covered' and now - self.seen_at >= 15:
                return self.stop('COVERED_LIMIT')
            if elapsed >= 600:
                return self.stop('BATTLE_TIMEOUT')
            return None
        elif pending in ('confirm_result', 'confirm_rank_up', 'close_promotion'):
            if pending in ('confirm_result', 'confirm_rank_up') and screen == 'promotion_reward':
                return self.send(frame, 'close_promotion', now)
            if pending in ('confirm_result', 'close_promotion') and screen == 'rank_up':
                return self.send(frame, 'confirm_rank_up', now)
            in_lobby = (screen in self.OPPONENTS) if self.options.mode == 'battle' else (screen == 'npc_list')
            if in_lobby:
                self.pending = None
                if self.options.max_battles is not None and self.battles >= self.options.max_battles:
                    return self.stop('BATTLE_LIMIT')
                if (self.options.mode == 'battle' and self.options.max_losses is not None
                        and self.loss_streak >= self.options.max_losses):
                    return self.stop('LOSS_LIMIT')
                return self.advance(frame, now, filter_result=filter_result)
        if screen == 'covered' and now - self.seen_at >= 15:
            return self.stop('COVERED_LIMIT')
        if pending in ('challenge', 'cancel_quick_match', 'confirm_result', 'confirm_rank_up', 'close_promotion'):
            if screen == self.sent_screen and elapsed >= 3:
                if self.repeat_attempts == 3:
                    return self.stop('NO_ANSWER')
                point = frame.targets.get(pending)
                if point is not None:
                    self.sent_at = now
                    self.repeat_attempts += 1
                    return Action(pending, point)
        timeout = {'select_npc': 3, 'slot_0': 3, 'slot_1': 3, 'slot_2': 3,
                   'buy_flags': 15, 'start': 30, 'quick_match': 30}.get(pending, 9)
        if elapsed >= timeout:
            return self.stop('PURCHASE_UNPROVEN' if pending == 'buy_flags' else 'NO_ANSWER')
        return None

    def _cancel_or_stop(self, frame, now, stop_reason=None):
        if 'cancel_refresh' in frame.targets:
            self.stop_after_cancel = stop_reason
            return self.send(frame, 'cancel_refresh', now)
        self.requested_paid_refresh = False
        return self.stop(stop_reason or 'NO_ANSWER')

    def _confirm_paid_refresh(self, frame, now):
        cap = self.options.max_refresh_gold
        gold = frame.gold if frame.gold is not None else self.last_gold
        if (not self.options.buy_refresh_gold
                or (cap is not None and self.gold_refreshes >= cap)
                or 'confirm_refresh_paid' not in frame.targets
                or not frame.refresh_cost
                or frame.remaining_refreshes is None
                or frame.remaining_refreshes <= 0
                or gold is None
                or gold < frame.refresh_cost):
            self.gold_refresh_declined = True
            return self._cancel_or_stop(frame, now)
        self.gold_before_refresh = gold, frame.refresh_cost
        return self.send(frame, 'confirm_refresh_paid', now)

    def _start_battle(self, frame, now):
        quick = frame.screen.endswith('_quick')
        if quick != self.quick_enabled:
            if not quick and 'quick_toggle' not in frame.targets:
                return self.send(frame, 'start', now)
            return self.send(frame, 'quick_toggle', now)
        return self.send(frame, 'quick_match' if quick else 'start', now)

    def _buy_flags(self, frame, now):
        cap = self.options.max_flag_skystone
        if not self.options.buy_flag_skystone or (cap is not None and self.purchases >= cap):
            return self.stop('OUT_OF_FLAGS')
        if not frame.price or frame.skystone is None or frame.skystone < frame.price:
            return self.stop('OUT_OF_FLAGS')
        if 'buy_flags' not in frame.targets:
            return self.stop('UNVERIFIED_CURRENCY')
        self.balance_before_buy = frame.skystone, frame.price
        return self.send(frame, 'buy_flags', now)

    def _connection_retry(self, frame, now, previous_screen):
        if self.connection_since is None:
            self.connection_since = now
        elif now - self.connection_since >= 60:
            return self.stop('CONNECTION_LOST')
        if previous_screen == 'connection_lost' and self.connection_seen is not None:
            self.sent_at += now - self.connection_seen
        self.connection_seen = now
        point = frame.targets.get('connection_retry')
        if point is not None and (self.connection_tap is None or now - self.connection_tap >= 5):
            self.connection_tap = now
            return Action('connection_retry', point)
        return None
