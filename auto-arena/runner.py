"""Drive Arena policy with a capture and input source supplied by the PC shell."""

import random
from time import monotonic

import numpy as np

from arena import ArenaRun
from base_frame import BASE_W, sharp_width
from run_waits import CONNECTION_WAIT, PICTURE_WAIT, SPINNER_POLL


POLL_SECONDS = 0.25
AUTO_OFF_GAP = 0.05, 0.4  # seconds between looks at AUTO: uneven, so they never keep step with the turning button
COOLDOWN_POLL_FAR = 10.0
COOLDOWN_POLL_NEAR = 1.0
COOLDOWN_NEAR_SECONDS = 10.0
LOG_UNKNOWN = 1.0
RECENT_FRAMES = 30
RECENT_EVERY = 0.5
NO_ANSWER_STOPS = ('NO_ANSWER', 'PURCHASE_UNPROVEN', 'QUICK_MODE_UNPROVEN')
# A list picture in these states can authorise a slot or Challenge tap, so it is judged.
FILTERED_PENDING = (None, 'slot_0', 'slot_1', 'slot_2', 'challenge')


class StopPressed(Exception):
    """Ends a tap before its button goes down."""


def _cooldown_sleep(run, now, options):
    remaining = run.waiting_cooldown_until - now
    if remaining <= 0:
        return POLL_SECONDS
    step = COOLDOWN_POLL_NEAR if remaining <= COOLDOWN_NEAR_SECONDS else min(COOLDOWN_POLL_FAR, remaining - COOLDOWN_NEAR_SECONDS)
    if options.max_seconds is not None:
        left = options.max_seconds - (now - run.started)
        if left <= 0:
            return 0.0
        step = min(step, left)
    return max(0.0, step)


def _window_text(source):
    looks = ((name, getattr(source, name, None)) for name in ('minimized', 'offscreen', 'content_width'))
    return ' '.join(f'{name}={look()}' for name, look in looks if callable(look))


def _still_text(diag_buf):
    return diag_buf.still() if diag_buf is not None else 'too few pictures kept to tell if it moves'


def run_arena(vision, source, options, stop, log, on_activity, *, clock=monotonic, on_update=None,
              diag_buf=None, on_buy_flags=None, on_refresh_gold=None, on_wait=None, hero_filter=None,
              on_minimized=None):
    """Source supplies capture, input_available and click. Stop is a threading.Event."""
    wall, held, spinner = clock, 0.0, None

    def clock():
        """Stands still while the game is minimized and while the server spinner turns."""
        return wall() - held

    started = clock()
    run = ArenaRun(options, started)
    run.last_image = None
    run.last_screen = 'unknown'
    run.last_screen_at = started
    run.unproven_purchase = None  # (tap, price, currency) from the tap until its proof
    last_tapped_frame = None
    activity_sent = False
    last_counts = (run.battles, run.purchases, run.free_refreshes, run.gold_refreshes)
    last_filter_sig = None
    waiting = False
    seen_screen = None
    seen_at = started
    unknown_since = None
    no_picture_since = None
    tapped_name = None
    tapped_at = None
    tapped_attempt = 0

    def note_screen(screen, at):
        nonlocal seen_screen, seen_at, unknown_since, tapped_name, tapped_at, tapped_attempt
        name = screen or 'unknown'
        if name == 'unknown':
            unknown_since = unknown_since if unknown_since is not None else at
            if at - unknown_since < LOG_UNKNOWN:
                return
            at = unknown_since
        else:
            unknown_since = None
        if name == seen_screen:
            return
        if tapped_name:
            ms = (at - tapped_at) * 1000
            prev = tapped_name
            log.trace(lambda n=name, ms=ms, prev=prev: f'screen {n} {ms:.0f} ms after {prev}')
            tapped_name = None
            tapped_at = None
            tapped_attempt = 0
        else:
            ms = (at - seen_at) * 1000
            log.trace(lambda n=name, ms=ms: f'screen {n} after {ms:.0f} ms')
        seen_screen = name
        seen_at = at
        run.last_screen = name
        run.last_screen_at = at

    def hold_after_stop():
        if stop.is_set():
            raise StopPressed

    def log_no_answer(name, since, attempt):
        secs = max(0.0, clock() - since)
        try_part = f', try {attempt}/3' if attempt else ''
        still = _still_text(diag_buf)
        log.trace(lambda n=name, s=secs, tp=try_part, st=still: f'no answer to {n} in {s:.1f} s{tp}, {st}')

    def wait_restored():
        nonlocal held, spinner
        since, before = wall(), held
        log.trace(lambda: f'game minimized: {_window_text(source)}')
        if on_minimized is not None:
            on_minimized()
        while source.minimized() and not stop.is_set():
            stop.wait(POLL_SECONDS)
            held = before + wall() - since
        held = before + wall() - since
        if spinner:
            spinner = tuple(at + held - before for at in spinner)
        log.trace(lambda g=held - before: f'game restored after {g:.1f} s')

    while not run.stop_reason:
        if stop.is_set():
            run.stop('STOPPED')
            break
        image = source.capture()
        if image is None and callable(getattr(source, 'minimized', None)) and source.minimized():
            wait_restored()
            no_picture_since = None
            continue
        captured_at = clock()
        if image is None:
            if no_picture_since is None:
                no_picture_since = captured_at
                log.trace(lambda: f'no picture: {_window_text(source)}')
            elif captured_at - no_picture_since >= PICTURE_WAIT:
                run.stop('NO_PICTURE')
                break
        else:
            if no_picture_since is not None:
                gone = captured_at - no_picture_since
                no_picture_since = None
                log.trace(lambda g=gone: f'picture back after {g:.1f} s')
            if isinstance(image, np.ndarray) and image.ndim == 3:
                run.last_image = image
                if diag_buf is not None:
                    diag_buf.remember(image, now=captured_at)
                h, w = image.shape[:2]
                if sharp_width(w, h) < BASE_W:
                    log.trace(lambda w=w, h=h: f'game too small: {w}x{h} sharp_width={sharp_width(w, h)} limit={BASE_W}')
                    run.stop('SMALL_SCREEN')
                    break
        frame = vision.inspect(image)
        if frame.screen == 'server_spinner' or spinner:
            now = wall()
            if spinner is None:
                spinner = now, held
                log.trace(lambda: 'spinner of the server in sight')
            since, before = spinner
            gone = now - since
            captured_at -= before + gone - held
            held = before + gone
            if frame.screen != 'server_spinner':
                log.trace(lambda g=gone: f'spinner of the server gone after {g:.1f} s')
                spinner = None
                run.answer_from = captured_at
                if run.connection_since is not None:
                    run.connection_since -= gone
                if run.connection_tap is not None:
                    run.connection_tap -= gone
            elif gone + (0 if run.connection_since is None else clock() - run.connection_since) >= CONNECTION_WAIT:
                log.trace(lambda g=gone: f'spinner of the server for {g:.1f} s: the connection is lost')
                run.stop('CONNECTION_LOST')
                break
            else:
                stop.wait(SPINNER_POLL)
                continue
        note_screen(frame.screen, captured_at)
        filter_result = None
        if (hero_filter is not None and options.mode == 'battle'
                and frame.screen in ArenaRun.OPPONENTS and run.pending in FILTERED_PENDING
                and isinstance(image, np.ndarray) and image.ndim == 3):
            allowed_now = [s for s in options.allowed_slots if s not in (run.lost_slots | frame.lost_slots)]
            filter_result = hero_filter.evaluate_board(image, allowed_slots=allowed_now,
                                                       lost_slots=(run.lost_slots | frame.lost_slots))
            sig = tuple((r.slot, r.matched, r.count, r.unconfirmed, r.eligible) for r in filter_result.rows)
            if sig != last_filter_sig:
                last_filter_sig = sig
                for line in filter_result.log_lines():
                    log.trace(lambda l=line: l)
        prev_purchases = run.purchases
        prev_free_ref = run.free_refreshes
        prev_wins = run.wins
        prev_gold_ref = run.gold_refreshes
        prev_gold_spent = run.gold_spent
        action = run.advance(frame, clock(), stopped=stop.is_set(), filter_result=filter_result)
        if run.unproven_purchase and run.pending != run.unproven_purchase[0]:
            run.unproven_purchase = None
        for note in run.notes:
            log.trace(lambda n=note: n)
        run.notes.clear()
        if run.free_refreshes > prev_free_ref or run.wins > prev_wins:
            last_filter_sig = None
        if run.purchases > prev_purchases:
            before, price, currency = run.flag_purchase
            log.trace(lambda before=before, after=frame.skystone, price=price, currency=currency, flags=frame.flags:
                      f'buy_flags: status=ok price={price} {currency} skystone before={before} after={after} '
                      f'flags={flags} proof=number')
            if on_buy_flags is not None:
                on_buy_flags(run, price, currency)
        if run.gold_refreshes > prev_gold_ref:
            delta = run.gold_spent - prev_gold_spent
            log.trace(lambda g=frame.gold, d=delta, n=run.gold_refreshes:
                      f'refresh_gold: status=ok gold_after={g} spent={d} count={n} proof=board')
            last_filter_sig = None
            if on_refresh_gold is not None:
                on_refresh_gold(run, delta)
        if run.stop_reason in NO_ANSWER_STOPS and tapped_name:
            log_no_answer(tapped_name, tapped_at if tapped_at is not None else captured_at, tapped_attempt)
        counts = (run.battles, run.purchases, run.free_refreshes, run.gold_refreshes)
        if counts != last_counts:
            last_counts = counts
            if on_update is not None:
                on_update(run)
        if run.activity and not activity_sent:
            activity_sent = True
            on_activity()
        if action is not None:
            if stop.is_set():
                run.stop('STOPPED')
                break
            if (getattr(source, 'CAN_FREEZE_CAPTURE', False) and last_tapped_frame is not None
                    and np.array_equal(image, last_tapped_frame)):
                run.stop('UNCHANGED_CAPTURE')
                break
            if not source.input_available():
                run.stop('INPUT_UNAVAILABLE')
                break
            if clock() - captured_at > POLL_SECONDS:
                run.stop('STALE_CAPTURE')
                break
            attempt = 0 if action.name == 'connection_retry' else run.repeat_attempts
            if attempt > 1 and tapped_name == action.name and tapped_at is not None:
                log_no_answer(action.name, tapped_at, attempt - 1)
            try_part = f' try {attempt}/3' if attempt else ''
            age_ms = (clock() - captured_at) * 1000
            try:
                # On Steam the pointer moves 50 ms before the button goes down.
                source.click(*action.point, before_down=hold_after_stop)
            except StopPressed:
                log.trace(lambda a=action: f'tap {a.name} held back: Stop was pressed')
                run.stop('STOPPED')
                break
            except Exception:
                log.trace(lambda a=action, tp=try_part: f'tap {a.name} {a.point}{tp}: failed, it may have been sent')
                raise
            log.trace(lambda a=action, tp=try_part, ms=age_ms: f'tap {a.name} {a.point}{tp} picture={ms:.0f} ms: sent')
            if action.name == 'confirm_refresh_paid':
                run.unproven_purchase = action.name, run.refresh_price, 'Gold'
            elif action.name == 'buy_flags':
                run.unproven_purchase = action.name, *run.flag_purchase[1:]
            tapped_name = action.name
            tapped_at = clock()
            tapped_attempt = attempt
            last_tapped_frame = image.copy()
        if waiting != (run.waiting_cooldown_until is not None):
            waiting = not waiting
            if on_wait is not None:
                on_wait(waiting)
        if waiting:
            wait = _cooldown_sleep(run, clock(), options)
        else:
            wait = random.uniform(*AUTO_OFF_GAP) if run.auto_off_looks else POLL_SECONDS
        stop.wait(wait)
    return run
