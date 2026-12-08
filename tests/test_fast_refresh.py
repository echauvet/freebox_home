"""Tests for the fast refresh stop rule (fast_refresh.py)."""

from freebox_home.fast_refresh import (
    STOP_STABLE,
    STOP_TARGET,
    STOP_TIMEOUT,
    FastRefreshTracker,
)


def run(tracker, samples, step=2):
    """Feed one signature every ``step`` seconds; return (time, reason) of the stop."""
    now = tracker.started
    for signature in samples:
        now += step
        reason = tracker.update(now, signature)
        if reason:
            return now - tracker.started, reason
    return None


def make(**kwargs):
    defaults = {"started": 1000.0, "duration": 60, "initial_signature": ("A",)}
    defaults.update(kwargs)
    return FastRefreshTracker(**defaults)


def test_stops_when_stable_after_a_change():
    # change at +4 s, then nothing: stop 20 s later
    assert run(make(), [("A",), ("B",)] + [("B",)] * 20) == (24, STOP_STABLE)


def test_slow_motor_not_cut_before_first_change():
    """io-homecontrol: position reported only after 50 s. The old rule stopped at 20 s."""
    samples = [("A",)] * 24 + [("B",)] + [("B",)] * 40  # change at +50 s
    # still polling at +50 s, then the 60 s maximum applies
    assert run(make(), samples) == (60, STOP_TIMEOUT)
    # with a longer maximum, it stops 20 s after the change
    assert run(make(duration=120), samples) == (70, STOP_STABLE)


def test_no_change_at_all_runs_until_max_duration():
    assert run(make(), [("A",)] * 100) == (60, STOP_TIMEOUT)


def test_target_reached_stops_immediately():
    position = {"value": 0}
    tracker = make(is_done=lambda: position["value"] == 50)

    def samples():
        for value in (10, 30, 50, 50, 50):
            position["value"] = value
            yield (value,)

    # 50 seen at +6 s, confirmed unchanged at +8 s
    assert run(tracker, samples()) == (8, STOP_TARGET)


def test_echoed_target_does_not_stop_while_moving():
    """The box may report the requested position at once; keep polling while
    the node still changes (other endpoints, real position catching up)."""
    tracker = make(is_done=lambda: True)
    samples = [("moving", 1), ("moving", 2), ("moving", 3), ("moving", 3)]
    assert run(tracker, samples) == (8, STOP_TARGET)


def test_target_needs_one_unchanged_poll():
    tracker = make(is_done=lambda: True)
    assert run(tracker, [("A",)]) == (2, STOP_TARGET)  # unchanged from initial
    tracker = make(is_done=lambda: True)
    assert run(tracker, [("B",), ("B",)]) == (4, STOP_TARGET)


def test_without_stop_when_stable_runs_full_duration():
    # alarm: arming countdown, keep following
    tracker = make(stop_when_stable=False)
    assert run(tracker, [("B",)] + [("B",)] * 100) == (60, STOP_TIMEOUT)


def test_target_never_reached_times_out():
    tracker = make(is_done=lambda: False)
    assert run(tracker, [(i,) for i in range(100)]) == (60, STOP_TIMEOUT)


def test_changed_flag():
    tracker = make()
    assert not tracker.changed
    tracker.update(1002, ("A",))
    assert not tracker.changed
    tracker.update(1004, ("B",))
    assert tracker.changed
