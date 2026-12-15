"""Tests for the pure helpers in logic/utilities.py."""

from datetime import date

from freebox_home.logic.utilities import (
    api_error_code,
    connection_state,
    freebox_model_name,
    is_reboot_due,
    is_token_refused,
    lan_port_name,
    lan_port_speed,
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
            ("fbxgw-r1/full", "Freebox Revolution"),
            ("fbxgw-r2/mini", "Freebox Mini 4K"),
            ("fbxgw-r1/one", "Freebox One"),
        ],
    )
    def test_known_models(self, model_id, name):
        assert freebox_model_name(model_id) == name

    @pytest.mark.parametrize("model_id", [None, "", "fbxgw42-r1", "iliadbox"])
    def test_unknown_models(self, model_id):
        assert freebox_model_name(model_id) is None


class TestConnectionState:
    """Connection state of ``GET /connection/``."""

    @pytest.mark.parametrize("state", ["going_up", "up", "going_down", "down"])
    def test_documented_states(self, state):
        assert connection_state(state) == state

    @pytest.mark.parametrize("state", [None, "", "UP", "maintenance", 1])
    def test_other_values_are_unknown(self, state):
        assert connection_state(state) is None


class TestLanPortName:
    """Display name of a LAN switch port."""

    def test_named_port(self):
        assert lan_port_name({"id": 1, "name": " Ethernet 1 "}) == "Ethernet 1"

    @pytest.mark.parametrize("name", [None, "", "  ", 3])
    def test_unnamed_port(self, name):
        assert lan_port_name({"id": 2, "name": name}) == "Port 2"


class TestLanPortSpeed:
    """Negotiated speed of a LAN switch port."""

    def test_link_up(self):
        assert lan_port_speed({"link": "up", "speed": "1000"}) == 1000

    def test_link_down_reports_no_speed(self):
        assert lan_port_speed({"link": "down", "speed": "1000"}) is None

    @pytest.mark.parametrize("speed", [None, "auto", ""])
    def test_unreadable_speed(self, speed):
        assert lan_port_speed({"link": "up", "speed": speed}) is None

    def test_unknown_port(self):
        assert lan_port_speed(None) is None


class TestApiErrorCode:
    """error_code of freebox-api errors (format of freebox-api 1.3.1)."""

    def test_request_error(self):
        err = Exception(
            'Request failed (APIResponse: {"success": false, "msg": "Pas de'
            ' device", "error_code": "nodev"})'
        )
        assert api_error_code(err) == "nodev"

    def test_login_error(self):
        err = Exception(
            'Starting session failed (APIResponse: {"success": false,'
            ' "error_code": "invalid_token", "msg": "Token inconnu"})'
        )
        assert api_error_code(err) == "invalid_token"
        assert is_token_refused(err)

    def test_invalid_json(self):
        err = Exception('Request failed (APIResponse: {"error_code": nodev})')
        assert api_error_code(err) is None

    def test_message_with_parentheses_and_newline(self):
        err = Exception(
            'Request failed (APIResponse: {"msg": "a (b)\\nc", "error_code": "x"})'
        )
        assert api_error_code(err) == "x"

    @pytest.mark.parametrize(
        "message",
        [
            "Connection refused",
            "Request failed (APIResponse: not json)",
            'Request failed (APIResponse: {"success": false})',
            'Request failed (APIResponse: {"error_code": 3})',
        ],
    )
    def test_no_code(self, message):
        assert api_error_code(Exception(message)) is None

    @pytest.mark.parametrize(
        "code", ["ratelimited", "internal_error", "denied_from_external_ip"]
    )
    def test_transient_login_errors_are_not_token_refusals(self, code):
        err = Exception(
            f'Starting session failed (APIResponse: {{"error_code": "{code}"}})'
        )
        assert not is_token_refused(err)


def test_device_identifiers():
    """Scoped to the box: a node and a disk with the same id stay apart."""
    from freebox_home.logic.utilities import (
        disk_device_identifier,
        node_device_identifier,
    )

    mac = "AA:BB:CC:DD:EE:FF"
    assert node_device_identifier(mac, 42) == f"{mac}-node_42"
    assert disk_device_identifier(mac, 42) == f"{mac}-disk_42"


def test_error_text():
    from freebox_home.logic.utilities import error_text

    assert error_text(ValueError("bad")) == "bad"
    assert error_text(TimeoutError()) == "TimeoutError"
