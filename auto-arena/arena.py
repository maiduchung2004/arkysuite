"""NPC Challenge and Battle run policy. Only verified observations can authorize taps."""

from dataclasses import dataclass
import random

from run_waits import ANSWER_WAIT, CONNECTION_TAP_EVERY, CONNECTION_WAIT, SAME_LOSS, TAPS, UNKNOWN_WAIT

MODES = ('npc', 'battle')
ALL_SLOTS = (0, 1, 2)
NPC_SLOT = 2
FLAGS_PER_PURCHASE = 5
SKYSTONE_PER_PURCHASE = 30
FRIENDSHIP_PER_PURCHASE = 100
SKYSTONE = 'Skystone'
FRIENDSHIP = 'Friendship Points'
# The lowest price (after a battle), only for the estimate beside the option. A run reads each price on its popup.
GOLD_PER_REFRESH = 5000
MAX_COOLDOWN_WAIT = 600.0
UNVERIFIED_HERO_LIMIT = 3
# Seconds a screen must be in sight before its first tap: the game draws the button but ignores a tap while the screen
# still opens. Measured: Buy ignored at 0.1 and taken at 0.6; the result's Confirm ignored at 0.15. Team screens took every
# first tap. A list coming back after a battle breaks the beaten opponent's row first: ignored at 0-0.3 (10 of 10), taken
# at 0.8.
POPUP_SETTLE = 0.6
RESULT_SETTLE = 1.5
LIST_SETTLE = 1.0
SETTLE = {
    **dict.fromkeys(('victory', 'quick_victory', 'defeat'), RESULT_SETTLE),
    **dict.fromkeys(('friendship_up', 'promotion_reward', 'rank_up', 'purchase_flags', 'purchase_quick_match',
                     'popup_refresh_free', 'popup_refresh_paid'), POPUP_SETTLE),
}
# Taps on a list: tried again after ANSWER_WAIT, at most TAPS times on one list (specs/WAITS.md W1, T5).
LIST_TAPS = ('select_npc', 'slot_0', 'slot_1', 'slot_2', 'challenge', 'refresh_free')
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
    # Of `price`: the option the game has selected on the flag purchase popup.
    currency: str | None = None
    lost_slots: frozenset[int] = frozenset()
    selected_slot: int | None = None
    gold: int | None = None
    refresh_cost: int | None = None
    remaining_refreshes: int | None = None
    break_streak: bool = False
    cooldown_minutes: int | None = None
    refresh_exhausted: bool = False
    # vision.BoardPicture; None while a row is not drawn.
    board: object = None


@dataclass(frozen=True)
class Action:
    name: str
    point: tuple[int, int]


class ArenaRun:
    """Call advance once per fresh frame, then send a returned action at most once."""

    RESULTS = {'victory', 'quick_victory', 'defeat'}
    FIGHTS = {'start', 'auto', 'quick_match'}
    AFTER_RESULT = ('confirm_result', 'confirm_rank_up', 'close_promotion', 'close_friendship')
    MAX_FRIENDSHIP_POPUPS = 4  # one for each hero of the team
    # The button turns while AUTO is on and then looks off in single pictures, so it must stand still as off.
    AUTO_OFF_LOOKS = 5
    AUTO_OFF_SECONDS = 0.6
    NPC_TEAM = {'npc_team_ready', 'npc_team_quick'}
    BATTLE_TEAM = {'battle_team_ready', 'battle_team_quick'}
    OPPONENTS = {'opponents', 'opponents_selected', 'opponents_retry'}
    LISTS = OPPONENTS | {'npc_list', 'npc_selected'}

    def __init__(self, options, started, *, choose=random.choice):
        self.options = options
        self.started = started
        self.choose = choose
        self.pending = None
        self.sent_screen = None
        self.sent_at = started
        self.answer_from = started  # the server still answers under its spinner: every answer wait starts again after it
        self.seen_at = started
        self.list_due = False  # a battle ended and its list is not on screen yet
        self.list_since = started - LIST_SETTLE
        self.screen = self.selected_slot = None
        self.battles = self.wins = self.losses = self.loss_streak = self.purchases = 0
        self.free_refreshes = 0
        self.gold_refreshes = 0
        self.gold_spent = 0
        self.quick_enabled = options.quick_battle
        self.lost_slots = set()
        self.lost_at = {}
        self.target_slot = None
        self.activity = False
        self.stop_reason = None
        # Skystone before the last flag purchase, its price and its currency.
        self.flag_purchase = None
        # The last list picture with the filter's answer, how many in a row show the same opponents with the same answer,
        # and since when the opponents are the same.
        self.list_frame = None
        self.filter_answer = None
        self.same_pictures = 0
        self.same_since = started
        # Tap -> number of tries and time of the last one, on the shown list since the last battle.
        self.list_taps = {}
        # New lists the game still owes (after a win or a confirmed refresh) and the board they must differ from,
        # None when that board was never seen.
        self.lists_due = 0
        self.board_before = None
        self.new_board = False
        self.board_fought = None
        # Board and Gold on the list picture of the last refresh tap.
        self.refresh_board = self.gold_before = None
        self.refresh_price = None
        # Since when the shown list gives no answer to act on.
        self.unjudged_since = None
        self.gold_refresh_declined = False
        self.waiting_cooldown_until = None
        self.unverified_boards = 0
        self.board_unverified_counted = False
        # The list kept for the win streak: the filter does not decide on it until its next result.
        self.unfiltered_board = None
        self.stop_after_cancel = None
        # Lines for the run log; the runner empties it. `noted` holds those already written for this list.
        self.notes = []
        self.noted = set()
        self.connection_since = None
        self.connection_seen = None
        self.connection_tap = None
        self.repeat_attempts = 0
        self.auto_off_looks = 0  # in a row, since seen_at
        self.friendship_popups = 0  # in this battle
        self.popup_over = None  # the step the friendship popup came up on

    @property
    def refreshes(self):
        return self.free_refreshes + self.gold_refreshes

    def _team_screens(self):
        return self.BATTLE_TEAM if self.options.mode == 'battle' else self.NPC_TEAM

    def _allowed_non_lost(self, frame):
        blocked = self.lost_slots | frame.lost_slots
        return [slot for slot in sorted(self.options.allowed_slots) if slot not in blocked]

    def _has_non_lost_slot(self):
        blocked = self.lost_slots | self.list_frame.lost_slots
        return any(slot not in blocked for slot in self.options.allowed_slots)

    def _choose_slot(self, frame, filter_result=None):
        allowed = self._allowed_non_lost(frame)
        if filter_result is not None:
            allowed_set = set(allowed)
            eligible = [slot for slot in sorted(filter_result.eligible_slots) if slot in allowed_set]
        else:
            eligible = allowed
        if not eligible:
            return None
        return eligible[0] if len(eligible) == 1 else self.choose(eligible)

    def _mark_lost(self, now):
        if self.target_slot is not None:
            self.lost_slots.add(self.target_slot)
            self.lost_at[self.target_slot] = now

    def _reset_board_state(self):
        self.lost_slots.clear()
        self.target_slot = None
        self.board_unverified_counted = False
        self.gold_refresh_declined = False
        self.waiting_cooldown_until = None
        self.unfiltered_board = None
        self.noted.clear()

    def _note_list(self, frame, now, filter_result):
        """Call once per picture. A new board needs two in a row: a single one can still hold the closing popup."""
        seen, self.list_frame = self.list_frame, frame
        alike = (frame.board is not None and seen is not None and seen.board is not None
                 and not frame.board.differs(seen.board))
        seen_answer, self.filter_answer = self.filter_answer, (
            filter_result and (filter_result.eligible_slots, filter_result.has_unconfirmed))
        self.same_pictures = (self.same_pictures + 1 if alike and self.filter_answer == seen_answer
                              else int(frame.board is not None))
        if not alike:
            self.same_since = now
        # With nothing to compare, a list is new once it stands for as long as a refresh may take to answer.
        self.new_board = bool(self.lists_due) and alike and (
            now - self.same_since >= 9 if self.board_before is None else frame.board.differs(self.board_before))
        if self.new_board:
            self.lists_due -= 1
            self.board_before = None if self.lists_due else frame.board
            self.refresh_board = frame.board
            # A list with nothing to compare is proven late: what happened since it appeared still counts.
            self.list_taps = {name: tap for name, tap in self.list_taps.items() if tap[1] >= self.same_since}
            old = {slot for slot in self.lost_slots if self.lost_at[slot] < self.same_since}
            if old:
                self.lost_slots -= old
                self.same_pictures = 0  # the filter answered without those rows

    def _board_changed(self, frame):
        return frame is self.list_frame and self.new_board

    def _filter_decides(self, frame):
        kept = self.unfiltered_board
        return bool(self.options.filter_heroes) and (kept is None or frame.board is None or frame.board.differs(kept))

    def _answer_counts(self, frame, filter_result):
        """One picture can be odd, and portraits can still be appearing, so two in a row must agree. A selected row needs
        a third: Challenge follows at once there, without the picture a slot tap would have given."""
        return filter_result is not None and self.same_pictures >= (3 if frame.screen == 'opponents_selected' else 2)

    def _target_allowed(self, frame, filter_result):
        """The filter's answer for the target on the very picture that authorises the tap; None while there is none."""
        if not self._filter_decides(frame):
            return True
        return self.target_slot in filter_result.eligible_slots if self._answer_counts(frame, filter_result) else None

    def _note_once(self, text):
        if text not in self.noted:
            self.noted.add(text)
            self.notes.append(text)

    def stop(self, reason):
        self.stop_reason = reason
        return None

    def send(self, frame, name, now):
        point = frame.targets.get(name)
        if point is None:
            return self.stop('UNVERIFIED_TARGET')
        tries, tapped_at = self.list_taps.get(name, (0, now))
        if tries and now - max(tapped_at, self.answer_from) < ANSWER_WAIT:
            return None
        if tries == TAPS:
            return self.stop('NO_ANSWER')
        if name in LIST_TAPS:
            self.list_taps[name] = tries + 1, now
        self.pending = name
        self.sent_screen = frame.screen
        self.sent_at = now
        self.repeat_attempts = tries + 1
        if name == 'challenge':
            self._note_fought(frame)
        elif name in ('confirm_refresh', 'confirm_refresh_paid'):
            self.lists_due += 1
            self.board_before = self.refresh_board
        return Action(name, point)

    def _note_fought(self, frame):
        # While a new list is due the shown one can be out of date, and the battle is against a list never seen.
        self.board_fought = None if self.lists_due else frame.board

    def count_result(self, screen, now):
        self.battles += 1
        self.activity = self.list_due = True
        self.list_taps.clear()
        if screen == 'defeat':
            self.losses += 1
            self.loss_streak += 1
            if self.options.mode == 'battle':
                self._mark_lost(now)
        else:
            self.wins += 1
            self.loss_streak = 0
            if self.options.mode == 'battle':
                self._reset_board_state()
                self.board_before, self.lists_due, self.same_since = self.board_fought, 1, now
        self.target_slot = None
        self.unfiltered_board = None

    def advance(self, frame, now, *, stopped=False, filter_result=None):
        if self.stop_reason:
            return None
        if stopped:
            return self.stop('STOPPED')
        if self.options.max_seconds is not None and now - self.started >= self.options.max_seconds:
            return self.stop('TIME_LIMIT')
        screen = frame.screen
        previous_screen = self.screen
        if previous_screen == 'covered' and screen != 'covered':
            self.sent_at += now - self.seen_at
            self.answer_from = min(now, self.answer_from + now - self.seen_at)
        if (screen, frame.selected_slot) != (self.screen, self.selected_slot):
            self.screen, self.selected_slot = screen, frame.selected_slot
            self.seen_at = now
        if self.list_due and screen in self.LISTS:
            self.list_due, self.list_since = False, now
        self.auto_off_looks = self.auto_off_looks + 1 if screen == 'battle_auto_off' else 0
        if screen in self.OPPONENTS:
            if frame is not self.list_frame:
                self._note_list(frame, now, filter_result)
        else:
            self.unjudged_since = None
        if screen in ('date_changed', 'unassigned_hero'):
            return self.stop(screen.upper())
        if screen == 'connection_lost':
            return self._connection_retry(frame, now, previous_screen)
        if self.connection_seen is not None and now - self.connection_seen >= SAME_LOSS and screen != 'covered':
            self.connection_since = self.connection_seen = self.connection_tap = None
        if screen == 'purchase_quick_match' and self.pending not in ('quick_match', 'cancel_quick_match'):
            return self.stop('UNEXPECTED_POPUP')
        if screen == 'popup_refresh_paid' and self.pending not in ('refresh_paid', 'confirm_refresh_paid', 'cancel_refresh'):
            return self.stop('UNEXPECTED_POPUP')
        if now - self.seen_at < SETTLE.get(screen, 0):
            return None
        if now - self.list_since < LIST_SETTLE and not self.pending:
            return None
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
                return self.send(frame, 'select_npc', now)
        elif screen in self.OPPONENTS:
            return self._pick_opponent(frame, now, filter_result=filter_result)
        if now - self.seen_at >= UNKNOWN_WAIT:
            return self.stop('COVERED_LIMIT' if screen == 'covered' else 'UNKNOWN_LIMIT')
        return None

    def _pick_opponent(self, frame, now, filter_result=None):
        filtered = self._filter_decides(frame)
        if filtered:
            if not self._answer_counts(frame, filter_result):
                return self._wait_for_list(now)
            if filter_result.has_unconfirmed:
                if not self.board_unverified_counted:
                    self.board_unverified_counted = True
                    self.unverified_boards += 1
                    if self.unverified_boards >= UNVERIFIED_HERO_LIMIT:
                        return self.stop('UNVERIFIED_HEROES')
            else:
                self.unverified_boards = 0
                self.board_unverified_counted = False
        slot = self.target_slot = self._choose_slot(frame, filter_result=filter_result if filtered else None)
        if slot is None and frame.board is None:
            # Nothing to prove a refresh with.
            return self._wait_for_list(now)
        self.unjudged_since = None
        if slot is not None:
            self.waiting_cooldown_until = None
            self.gold_refresh_declined = False
            if frame.screen == 'opponents_selected' and frame.selected_slot == slot and 'challenge' in frame.targets:
                return self.send(frame, 'challenge', now)
            return self.send(frame, f'slot_{slot}', now)
        if frame.refresh_exhausted:
            return self.stop('NO_OPPONENT')
        if 'refresh_free' in frame.targets:
            self.waiting_cooldown_until = None
            self.gold_refresh_declined = False
            self.refresh_board = frame.board
            return self.send(frame, 'refresh_free', now)
        cap = self.options.max_refresh_gold
        if ('refresh_paid' in frame.targets
                and self.options.buy_refresh_gold
                and not self.gold_refresh_declined
                and (cap is None or self.gold_refreshes < cap)):
            if self.lists_due:
                # Gold would pay to replace a list the game is about to replace anyway.
                self._note_once('refresh_paid: not tapped, the list is not proven new yet')
            elif frame.gold is None:
                self._note_once('refresh_paid: not tapped, Gold not read on this picture')
            else:
                self.waiting_cooldown_until = None
                self.refresh_board, self.gold_before = frame.board, frame.gold
                return self.send(frame, 'refresh_paid', now)
        if self.waiting_cooldown_until is None:
            wait = (min(MAX_COOLDOWN_WAIT, max(60.0, float(frame.cooldown_minutes) * 60.0))
                    if frame.cooldown_minutes is not None else MAX_COOLDOWN_WAIT)
            self.waiting_cooldown_until = now + wait
        return None

    def _wait_for_list(self, now):
        self.waiting_cooldown_until = None
        if self.unjudged_since is None:
            self.unjudged_since = now
        return self.stop('UNKNOWN_LIMIT') if now - self.unjudged_since >= 30 else None

    def _resolve(self, frame, now, filter_result=None):
        screen = frame.screen
        elapsed = now - self.sent_at
        unanswered = now - max(self.sent_at, self.answer_from) >= ANSWER_WAIT
        pending = self.pending
        if screen == 'friendship_up' and self.friendship_popups < self.MAX_FRIENDSHIP_POPUPS:
            # Gone and back again, with no spinner in between, is the popup of the next hero.
            if pending in self.FIGHTS or pending in self.AFTER_RESULT and (
                    pending != 'close_friendship' or self.seen_at > self.sent_at >= self.answer_from):
                if pending != 'close_friendship':
                    self.popup_over = pending
                self.friendship_popups += 1
                return self.send(frame, 'close_friendship', now)
        if pending == 'close_friendship' and screen in self.RESULTS:
            if self.popup_over not in self.FIGHTS:
                return self.send(frame, 'confirm_result', now)
            pending = self.pending = self.popup_over  # the result under the popup is not counted yet
        team_screens = self._team_screens()
        if pending == 'select_npc':
            if screen == 'npc_selected' and frame.selected_slot == NPC_SLOT:
                return self.send(frame, 'challenge', now)
            if screen in ('npc_list', 'npc_selected') and unanswered:
                return self.send(frame, pending, now)
        elif pending in ('slot_0', 'slot_1', 'slot_2'):
            if screen == 'opponents_retry' and frame.selected_slot == self.target_slot:
                if self.seen_at == now:
                    return None  # one odd picture must not cost the row, or Gold for a refresh
                self._mark_lost(now)
                self.target_slot = None
                self.pending = None
                return self._pick_opponent(frame, now, filter_result=filter_result)
            if screen in self.OPPONENTS:
                allowed = self._target_allowed(frame, filter_result)
                if allowed is None and elapsed < 9:
                    return None
                if allowed is False:
                    self.pending = None
                    return self._pick_opponent(frame, now, filter_result=filter_result)
                if allowed:
                    if (screen == 'opponents_selected' and frame.selected_slot == self.target_slot
                            and self.target_slot not in frame.lost_slots):
                        return self.send(frame, 'challenge', now)
                    if unanswered:
                        return self.send(frame, pending, now)
        elif pending == 'refresh_free':
            if screen == 'popup_refresh_free':
                refused = self._refuse_refresh(frame)
                if refused:
                    return self._cancel_or_stop(frame, now, *refused)
                return self.send(frame, 'confirm_refresh', now)
            if screen in self.OPPONENTS and unanswered:
                if 'refresh_free' not in frame.targets:
                    self.pending = None
                    return self._pick_opponent(frame, now, filter_result=filter_result)
                if frame.board is not None:
                    self.refresh_board = frame.board
                    return self.send(frame, pending, now)
        elif pending == 'refresh_paid':
            if screen == 'popup_refresh_paid':
                refused = self._refuse_refresh(frame)
                if refused:
                    return self._cancel_or_stop(frame, now, *refused)
                return self._confirm_paid_refresh(frame, now)
            if screen in self.OPPONENTS and unanswered:
                if self.repeat_attempts == TAPS:
                    return self.stop('NO_ANSWER')
                point = frame.targets.get('refresh_paid')
                if point is not None and frame.board is not None and frame.gold is not None:
                    self.refresh_board, self.gold_before = frame.board, frame.gold
                    self.sent_at = now
                    self.repeat_attempts += 1
                    return Action('refresh_paid', point)
        elif pending == 'confirm_refresh':
            if self._board_changed(frame):
                self._reset_board_state()
                self.free_refreshes += 1
                self.pending = None
                return self.advance(frame, now, filter_result=filter_result)
            if screen in self.OPPONENTS:
                if elapsed >= 9:
                    return self.stop('NO_ANSWER')
                return None
            if screen == 'popup_refresh_free' and unanswered:
                if self.repeat_attempts == TAPS:
                    return self.stop('NO_ANSWER')
                point = frame.targets.get('confirm_refresh')
                if point is not None:
                    self.sent_at = now
                    self.repeat_attempts += 1
                    return Action('confirm_refresh', point)
        elif pending == 'confirm_refresh_paid':
            # One-shot Gold Refresh: never retry the Confirm tap.
            if self._board_changed(frame):
                self.gold_refreshes += 1
                self.gold_spent += self.refresh_price
                self._reset_board_state()
                self.pending = None
                return self.advance(frame, now, filter_result=filter_result)
            if elapsed >= 9:
                return self.stop('PURCHASE_UNPROVEN')
            return None
        elif pending == 'cancel_refresh':
            if screen in self.OPPONENTS:
                self.pending = None
                if self.stop_after_cancel:
                    reason = self.stop_after_cancel
                    self.stop_after_cancel = None
                    return self.stop(reason)
                return self.advance(frame, now, filter_result=filter_result)
            if screen in ('popup_refresh_free', 'popup_refresh_paid') and unanswered:
                if self.repeat_attempts == TAPS:
                    return self.stop('NO_ANSWER')
                point = frame.targets.get('cancel_refresh')
                if point is not None:
                    self.sent_at = now
                    self.repeat_attempts += 1
                    return Action('cancel_refresh', point)
        elif pending in ('challenge', 'quick_toggle', 'buy_flags', 'cancel_quick_match'):
            if screen in team_screens:
                if pending == 'buy_flags':
                    if not self._flags_bought(frame):
                        if elapsed >= 15:
                            return self.stop('PURCHASE_UNPROVEN')
                        return None
                    self.purchases += 1
                    self.pending = None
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
                self.pending, self.sent_screen, self.sent_at, self.repeat_attempts = 'auto', screen, now, 0
                return None
            if screen in self.RESULTS:
                if (screen == 'quick_victory') != (pending == 'quick_match'):
                    return self.stop('UNEXPECTED_RESULT')
                self.count_result(screen, now)
                return self.send(frame, 'confirm_result', now)
        elif pending == 'auto':
            if screen in ('victory', 'defeat'):
                self.count_result(screen, now)
                return self.send(frame, 'confirm_result', now)
            if screen == 'covered' and now - self.seen_at >= UNKNOWN_WAIT:
                return self.stop('COVERED_LIMIT')
            if elapsed >= 600:
                return self.stop('BATTLE_TIMEOUT')
            still_off = self.auto_off_looks >= self.AUTO_OFF_LOOKS and now - self.seen_at >= self.AUTO_OFF_SECONDS
            if still_off and (unanswered or not self.repeat_attempts):
                if self.repeat_attempts == TAPS:
                    return self.stop('NO_ANSWER')
                self.sent_at = now
                self.repeat_attempts += 1
                return Action('auto', frame.targets['auto'])
            return None
        elif pending in self.AFTER_RESULT and not (pending == 'close_friendship' and self.popup_over in self.FIGHTS):
            if pending != 'close_promotion' and screen == 'promotion_reward':
                return self.send(frame, 'close_promotion', now)
            if pending != 'confirm_rank_up' and screen == 'rank_up':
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
        if screen == 'covered' and pending != 'buy_flags':
            return self.stop('COVERED_LIMIT') if now - self.seen_at >= UNKNOWN_WAIT else None
        if pending in ('challenge', 'cancel_quick_match', *self.AFTER_RESULT):
            if screen == self.sent_screen and unanswered:
                if self.repeat_attempts == TAPS:
                    return self.stop('NO_ANSWER')
                if pending == 'challenge' and self.options.mode == 'battle':
                    allowed = self._target_allowed(frame, filter_result)
                    if allowed is False or frame.selected_slot != self.target_slot:
                        self.pending = None
                        return self._pick_opponent(frame, now, filter_result=filter_result)
                    if allowed:
                        return self.send(frame, pending, now)
                elif pending in frame.targets:
                    self.sent_at = now
                    self.repeat_attempts += 1
                    return Action(pending, frame.targets[pending])
        timeout = {'buy_flags': 15, 'start': 30, 'quick_match': 30}.get(pending, 9)
        if elapsed >= timeout:
            return self.stop('PURCHASE_UNPROVEN' if pending == 'buy_flags' else 'NO_ANSWER')
        return None

    def _refuse_refresh(self, frame):
        """Returns (why, stop reason or None) when a refresh popup of either kind must be cancelled, else None."""
        if frame.remaining_refreshes == 0:
            return 'no refreshes left', 'NO_OPPONENT'
        if self.options.keep_streak and frame.break_streak and self._has_non_lost_slot():
            self.unfiltered_board = self.refresh_board
            return 'it would end the win streak', None
        return None

    def _cancel_or_stop(self, frame, now, why, stop_reason=None):
        self.notes.append(f'{frame.screen}: cancelled, {why}')
        if 'cancel_refresh' in frame.targets:
            self.stop_after_cancel = stop_reason
            return self.send(frame, 'cancel_refresh', now)
        return self.stop(stop_reason or 'NO_ANSWER')

    def _confirm_paid_refresh(self, frame, now):
        cap = self.options.max_refresh_gold
        if not self.options.buy_refresh_gold or (cap is not None and self.gold_refreshes >= cap):
            why = f'limit of {cap} reached'
        elif 'confirm_refresh_paid' not in frame.targets or not frame.refresh_cost:
            why = 'price not read'
        elif frame.remaining_refreshes is None or frame.remaining_refreshes <= 0:
            why = 'remaining refreshes not read'
        elif self.gold_before < frame.refresh_cost:
            why = f'price {frame.refresh_cost} is above the {self.gold_before} Gold on the list'
        else:
            self.refresh_price = frame.refresh_cost
            return self.send(frame, 'confirm_refresh_paid', now)
        self.gold_refresh_declined = True
        return self._cancel_or_stop(frame, now, why)

    def _start_battle(self, frame, now):
        self.friendship_popups = 0
        quick = frame.screen.endswith('_quick')
        if quick != self.quick_enabled:
            if not quick and 'quick_toggle' not in frame.targets:
                return self.send(frame, 'start', now)
            return self.send(frame, 'quick_toggle', now)
        return self.send(frame, 'quick_match' if quick else 'start', now)

    def _buy_flags(self, frame, now):
        """The game selects Friendship Points while it still sells flags for them (once a day), else Skystone."""
        cap = self.options.max_flag_skystone
        if not self.options.buy_flag_skystone or (cap is not None and self.purchases >= cap):
            return self.stop('OUT_OF_FLAGS')
        if ('buy_flags' not in frame.targets or not frame.price or frame.skystone is None
                or frame.currency not in (FRIENDSHIP, SKYSTONE)):
            # The popup may still be opening.
            return None if now - self.seen_at < 3 else self.stop('UNVERIFIED_CURRENCY')
        if frame.currency == SKYSTONE and frame.skystone < frame.price:
            return self.stop('OUT_OF_FLAGS')
        self.flag_purchase = frame.skystone, frame.price, frame.currency
        return self.send(frame, 'buy_flags', now)

    def _flags_bought(self, frame):
        before, price, currency = self.flag_purchase
        if frame.flags is None or frame.skystone is None:
            return False
        if currency == SKYSTONE:
            return frame.flags > 0 and frame.skystone == before - price
        # The team screen does not show Friendship Points. A whole pack, since one flag can also come back with time.
        return frame.flags >= FLAGS_PER_PURCHASE and frame.skystone == before

    def _connection_retry(self, frame, now, previous_screen):
        if self.connection_since is None:
            self.connection_since = now
        elif now - self.connection_since >= CONNECTION_WAIT:
            return self.stop('CONNECTION_LOST')
        if previous_screen == 'connection_lost' and self.connection_seen is not None:
            gone = now - self.connection_seen
            self.sent_at += gone
            self.list_taps = {name: (tries, at + gone) for name, (tries, at) in self.list_taps.items()}
        self.connection_seen = now
        point = frame.targets.get('connection_retry')
        if point is not None and (self.connection_tap is None or now - self.connection_tap >= CONNECTION_TAP_EVERY):
            self.connection_tap = now
            return Action('connection_retry', point)
        return None
