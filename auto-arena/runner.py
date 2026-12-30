"""Drive Arena policy with a capture and input source supplied by the PC shell."""

from time import monotonic

import numpy as np

from arena import ArenaRun


POLL_SECONDS = 0.25


POLL_SECONDS = 0.25
LOG_UNKNOWN = 1.0
RECENT_FRAMES = 30
RECENT_EVERY = 0.5
NO_ANSWER_STOPS = ('NO_ANSWER', 'PURCHASE_UNPROVEN', 'QUICK_MODE_UNPROVEN')
SELECT_ACTIONS = ('select_npc', 'slot_0', 'slot_1', 'slot_2')


def _window_text(source):
    looks = ((name, getattr(source, name, None)) for name in ('minimized', 'offscreen', 'content_width'))
    return ' '.join(f'{name}={look()}' for name, look in looks if callable(look))


def _still_text(diag_buf):
    return diag_buf.still() if diag_buf is not None else 'too few pictures kept to tell if it moves'


def run_arena(vision, source, options, stop, log, on_activity, *, clock=monotonic, on_update=None,
              diag_buf=None, on_buy_flags=None):
    """Source supplies capture, input_available and click. Stop is a threading.Event."""
    started = clock()
    run = ArenaRun(options, started)
    run.last_image = None
    run.last_screen = 'unknown'
    run.last_screen_at = started
    last_tapped_frame = None
    activity_sent = False
    last_counts = (run.battles, run.purchases, run.refreshes)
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

    def log_no_answer(name, since, attempt):
        secs = max(0.0, clock() - since)
        try_part = f', try {attempt}/3' if attempt else ''
        still = _still_text(diag_buf)
        log.trace(lambda n=name, s=secs, tp=try_part, st=still: f'no answer to {n} in {s:.1f} s{tp}, {st}')

    while not run.stop_reason:
        if stop.is_set():
            run.stop('STOPPED')
            break
        image = source.capture()
        captured_at = clock()
        if image is None:
            if no_picture_since is None:
                no_picture_since = captured_at
                log.trace(lambda: f'no picture: {_window_text(source)}')
        else:
            if no_picture_since is not None:
                gone = captured_at - no_picture_since
                no_picture_since = None
                log.trace(lambda g=gone: f'picture back after {g:.1f} s')
            if isinstance(image, np.ndarray) and image.ndim == 3:
                run.last_image = image
                if diag_buf is not None:
                    diag_buf.remember(image, now=captured_at)
        frame = vision.inspect(image)
        note_screen(frame.screen, captured_at)
        prev_purchases = run.purchases
        prev_balance = run.balance_before_buy
        action = run.advance(frame, clock(), stopped=stop.is_set())
        if run.purchases > prev_purchases:
            if prev_balance is not None:
                bal, price = prev_balance
                log.trace(lambda bal=bal, after=frame.skystone, price=price, flags=frame.flags:
                          f'buy_flags: status=ok skystone before={bal} after={after} expected={bal - price} '
                          f'flags={flags} proof=number')
            if on_buy_flags is not None:
                on_buy_flags(run)
        if run.stop_reason in NO_ANSWER_STOPS and tapped_name:
            log_no_answer(tapped_name, tapped_at if tapped_at is not None else captured_at, tapped_attempt)
        counts = (run.battles, run.purchases, run.refreshes)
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
            if action.name == 'connection_retry':
                attempt = 0
            elif action.name in SELECT_ACTIONS:
                attempt = run.select_attempts
            else:
                attempt = run.repeat_attempts
            if attempt > 1 and tapped_name == action.name and tapped_at is not None:
                log_no_answer(action.name, tapped_at, attempt - 1)
            try_part = f' try {attempt}/3' if attempt else ''
            age_ms = (clock() - captured_at) * 1000
            log.trace(lambda a=action, tp=try_part, ms=age_ms: f'tap {a.name} {a.point}{tp} picture={ms:.0f} ms: sent')
            if stop.is_set():
                run.stop('STOPPED')
                break
            source.click(*action.point)
            tapped_name = action.name
            tapped_at = clock()
            tapped_attempt = attempt
            last_tapped_frame = image.copy()
        stop.wait(POLL_SECONDS)
    return run
