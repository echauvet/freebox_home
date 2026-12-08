"""Tests for sanitize_options and option defaults."""

from freebox_home.validation import (
    DEFAULT_REBOOT_INTERVAL_DAYS,
    DEFAULT_TEMP_REFRESH_INTERVAL,
    FreeboxOptions,
    parse_time,
    sanitize_options,
)
import pytest


def test_defaults_when_empty():
    assert sanitize_options({}) == FreeboxOptions()


def test_scheduled_reboot_disabled_by_default():
    assert DEFAULT_REBOOT_INTERVAL_DAYS == 0
    assert sanitize_options({}).reboot_interval_days == 0


def test_valid_values_kept():
    options = sanitize_options(
        {
            "reboot_interval_days": 7,
            "reboot_time": " 04:30 ",
            "temp_refresh_interval": 3,
            "temp_refresh_duration": 90,
            "alarm_code": "1234",
        }
    )
    assert options == FreeboxOptions(7, "04:30", 3, 90, "1234")
    assert options.reboot_hour_minute == (4, 30)


@pytest.mark.parametrize("bad", [0, -1, 6, "abc", None])
def test_invalid_fast_interval_falls_back(bad):
    # A 0 s interval used to create a tight polling loop.
    assert (
        sanitize_options({"temp_refresh_interval": bad}).temp_refresh_interval
        == DEFAULT_TEMP_REFRESH_INTERVAL
    )


def test_invalid_reboot_time_falls_back():
    assert sanitize_options({"reboot_time": "25:00"}).reboot_time == "03:00"


@pytest.mark.parametrize("empty", ["", "   ", None])
def test_empty_alarm_code_means_none(empty):
    assert sanitize_options({"alarm_code": empty}).alarm_code is None


def test_parse_time():
    assert parse_time("7:05") == (7, 5)
    with pytest.raises(ValueError):
        parse_time("7h05")
