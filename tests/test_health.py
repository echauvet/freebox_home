"""Tests for the io-homecontrol health rules (logic/health.py)."""

from freebox_home.logic.health import (
    IO_FAILURE_WINDOW,
    MIN_UPTIME_FOR_AUTO_REBOOT,
    IoHealth,
    may_auto_reboot,
)
import pytest


def test_one_failure_is_not_a_hang():
    """A single shutter that does not move may just be blocked."""
    health = IoHealth()
    health.record(0, 1, reacted=False)
    assert not health.hung(0)


def test_two_devices_in_a_row_are_a_hang():
    health = IoHealth()
    health.record(0, 1, reacted=False)
    health.record(60, 2, reacted=False)
    assert health.hung(60)
    health.reset()
    assert not health.hung(60)


def test_one_device_needs_three_failures():
    """Two orders to a Velux that refuses to open in the rain are no hang."""
    health = IoHealth()
    health.record(0, 1, reacted=False)
    health.record(60, 1, reacted=False)
    assert not health.hung(60)
    health.record(120, 1, reacted=False)
    assert health.hung(120)


def test_a_reaction_clears_the_failures():
    health = IoHealth()
    health.record(0, 1, reacted=False)
    health.record(30, 1, reacted=True)
    health.record(60, 2, reacted=False)
    assert not health.hung(60)


def test_old_failures_do_not_count():
    health = IoHealth()
    health.record(0, 1, reacted=False)
    health.record(IO_FAILURE_WINDOW, 2, reacted=False)
    assert not health.hung(IO_FAILURE_WINDOW)
    health.record(IO_FAILURE_WINDOW + 1, 1, reacted=False)
    assert health.hung(IO_FAILURE_WINDOW + 1)
    # Failures age out on their own as well.
    assert not health.hung(3 * IO_FAILURE_WINDOW)


@pytest.mark.parametrize(
    ("uptime", "allowed"),
    [
        (None, False),
        (0, False),
        (MIN_UPTIME_FOR_AUTO_REBOOT - 1, False),
        (MIN_UPTIME_FOR_AUTO_REBOOT, True),
        (48 * 3600, True),
    ],
)
def test_may_auto_reboot(uptime, allowed):
    """Never right after a boot: a reboot that does not help must not loop."""
    assert may_auto_reboot(uptime) is allowed
