"""Drive Arena policy with a capture and input source supplied by the PC shell."""

from time import monotonic

import numpy as np

from arena import ArenaRun


POLL_SECONDS = 0.25


def run_arena(vision, source, options, stop, log, on_activity, *, clock=monotonic, on_update=None):
    """Source supplies capture, input_available and click. Stop is a threading.Event."""
    run = ArenaRun(options, clock())
    last_tapped_frame = None
    activity_sent = False
    last_counts = (run.battles, run.purchases, run.refreshes)
    while not run.stop_reason:
        if stop.is_set():
            run.stop('STOPPED')
            break
        image = source.capture()
        captured_at = clock()
        frame = vision.inspect(image)
        previous_screen = run.screen
        action = run.advance(frame, clock(), stopped=stop.is_set())
        if run.screen != previous_screen:
            log.trace(lambda: f'screen {frame.screen}')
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
            log.trace(lambda: f'tap {action.name} {action.point} picture={(clock() - captured_at) * 1000:.0f} ms')
            if stop.is_set():
                run.stop('STOPPED')
                break
            source.click(*action.point)
            last_tapped_frame = image.copy()
        stop.wait(POLL_SECONDS)
    return run
