"""Tests for sanitize_options and option defaults."""

from freebox_home.logic.validation import (
    CONF_POLL_HOME_INTERVAL,
    CONF_POLL_STORAGE_INTERVAL,
    DEFAULT_REBOOT_INTERVAL_DAYS,
    DEFAULT_TEMP_REFRESH_INTERVAL,
    POLLING_OPTIONS,
    FreeboxOptions,
    parse_time,
    sanitize_options,
    validate_reboot_time,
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


def test_polling_defaults():
    options = sanitize_options({})
    for key, option in POLLING_OPTIONS.items():
        assert getattr(options, key) == option.default
        low, high = option.bounds
        assert low <= option.default <= high


def test_polling_option_kept():
    options = sanitize_options(
        {CONF_POLL_HOME_INTERVAL: 10, CONF_POLL_STORAGE_INTERVAL: "3600"}
    )
    assert options.poll_home_interval == 10
    assert options.poll_storage_interval == 3600


@pytest.mark.parametrize("bad", [0, 1, 301, "abc"])
def test_invalid_polling_option_falls_back(bad):
    # Below its minimum a group would flood the box with requests.
    assert sanitize_options({CONF_POLL_HOME_INTERVAL: bad}).poll_home_interval == (
        POLLING_OPTIONS[CONF_POLL_HOME_INTERVAL].default
    )


@pytest.mark.parametrize(
    ("value", "stored"),
    [("4:30", "04:30"), (" 04:30 ", "04:30"), ("23:59:00", "23:59")],
)
def test_reboot_time_normalised(value, stored):
    # The time selector returns HH:MM:SS; options are stored as HH:MM.
    assert validate_reboot_time(value) == stored


@pytest.mark.parametrize("bad", ["24:00", "4:5", "7h05", 430, None])
def test_invalid_reboot_time(bad):
    with pytest.raises(ValueError):
        validate_reboot_time(bad)


def test_auto_reboot_option():
    """On by default; anything but a boolean falls back to the default."""
    assert sanitize_options({}).auto_reboot is True
    assert sanitize_options({"auto_reboot": False}).auto_reboot is False
    assert sanitize_options({"auto_reboot": "no"}).auto_reboot is True
