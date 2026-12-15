"""Tests of the request pacing (run: python -m pytest tests/)."""

from freebox_home.logic.pacing import MIN_REQUEST_GAP, RequestPacer
import pytest


def test_first_request_not_delayed():
    """Nothing to wait for before the first request."""
    assert RequestPacer().delay(100.0) == 0.0


def test_gap_after_a_request():
    """The next request waits for what is left of the gap."""
    pacer = RequestPacer(gap=0.25)
    pacer.finished(100.0)
    assert pacer.delay(100.0) == 0.25
    assert pacer.delay(100.1) == pytest.approx(0.15)
    assert pacer.delay(100.25) == 0.0
    assert pacer.delay(105.0) == 0.0


def test_default_gap():
    """The default gap is the module constant."""
    pacer = RequestPacer()
    pacer.finished(0.0)
    assert pacer.delay(0.0) == MIN_REQUEST_GAP
