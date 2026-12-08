"""Tests for the pure helpers in utilities.py."""

from datetime import date

from freebox_home.utilities import (
    freebox_model_name,
    is_reboot_due,
    safe_get,
    truncate_string,
)
import pytest


class TestSafeGet:
    def test_nested(self):
        assert safe_get({"a": {"b": {"c": 1}}}, "a", "b", "c") == 1

    def test_missing_returns_default(self):
        assert safe_get({"a": {}}, "a", "b", default="x") == "x"

    def test_none_value_returns_default(self):
        assert safe_get({"a": None}, "a", default=0) == 0

    def test_non_dict_level_returns_default(self):
        assert safe_get({"a": [1, 2]}, "a", "b", default=None) is None

    def test_root_not_a_dict(self):
        assert safe_get(None, "a", default=5) == 5

    def test_falsy_values_are_kept(self):
        assert safe_get({"a": 0}, "a", default=9) == 0
        assert safe_get({"a": False}, "a", default=True) is False


class TestTruncateString:
    def test_short_unchanged(self):
        assert truncate_string("abc", 10) == "abc"

    def test_exact_length_unchanged(self):
        assert truncate_string("a" * 10, 10) == "a" * 10

    def test_truncated_with_suffix(self):
        result = truncate_string("a" * 20, 10)
        assert result == "a" * 7 + "..."
        assert len(result) == 10


class TestIsRebootDue:
    def test_disabled(self):
        assert not is_reboot_due(date(2026, 1, 1), date(2026, 2, 1), 0)

    def test_not_initialised(self):
        assert not is_reboot_due(None, date(2026, 1, 1), 7)

    def test_before_interval(self):
        assert not is_reboot_due(date(2026, 1, 1), date(2026, 1, 7), 7)

    def test_exactly_interval(self):
        # Day N, not N+1: the old implementation was off by one day.
        assert is_reboot_due(date(2026, 1, 1), date(2026, 1, 8), 7)

    def test_overdue_after_downtime(self):
        assert is_reboot_due(date(2026, 1, 1), date(2026, 3, 1), 7)

    def test_daily(self):
        assert not is_reboot_due(date(2026, 1, 1), date(2026, 1, 1), 1)
        assert is_reboot_due(date(2026, 1, 1), date(2026, 1, 2), 1)


class TestFreeboxModelName:
    """Commercial names of the Freebox servers."""

    @pytest.mark.parametrize(
        ("model_id", "name"),
        [
            ("fbxgw9-r1/full", "Freebox Ultra"),
            ("fbxgw8-r1/full", "Freebox Pop"),
            ("fbxgw7-r1/full", "Freebox Delta"),
            ("fbxgw-r2/full", "Freebox Revolution"),
        ],
    )
    def test_known_models(self, model_id, name):
        assert freebox_model_name(model_id) == name

    @pytest.mark.parametrize("model_id", [None, "", "fbxgw42-r1", "iliadbox"])
    def test_unknown_models(self, model_id):
        assert freebox_model_name(model_id) is None
