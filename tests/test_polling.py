"""Tests for the refresh policy (logic/polling.py)."""

from freebox_home.logic.polling import (
    HOME_INTERVAL_ALARM,
    HOME_INTERVAL_IDLE,
    HOME_INTERVAL_PUSHED,
    HOSTS_INTERVAL,
    HOSTS_INTERVAL_PUSHED,
    MSG_HOME,
    MSG_LAN_HOST,
    MSG_OTHER,
    MSG_REGISTER,
    RECONNECT_INITIAL,
    RECONNECT_MAX,
    Backoff,
    classify_message,
    event_node_id,
    home_interval,
    host_mac,
    hosts_interval,
    ws_event_url,
)
import pytest


class TestIntervals:
    def test_alarm_sensors_polled_fast(self):
        assert home_interval(["shutter", "pir"], False) == HOME_INTERVAL_ALARM
        assert home_interval(["dws"], False) == HOME_INTERVAL_ALARM
        assert home_interval(["alarm"], False) == HOME_INTERVAL_ALARM
        assert home_interval(["kfb"], False) == HOME_INTERVAL_ALARM

    def test_no_alarm_sensor_polled_slowly(self):
        assert (
            home_interval(["shutter", "basic_shutter", None], False)
            == HOME_INTERVAL_IDLE
        )
        assert home_interval([], False) == HOME_INTERVAL_IDLE

    def test_pushed_home_events_relax_polling(self):
        assert home_interval(["pir"], True) == HOME_INTERVAL_PUSHED

    def test_accepts_a_generator(self):
        assert home_interval((c for c in ["pir"]), False) == HOME_INTERVAL_ALARM

    def test_hosts(self):
        assert hosts_interval(False) == HOSTS_INTERVAL
        assert hosts_interval(True) == HOSTS_INTERVAL_PUSHED

    def test_home_base_option(self):
        # the option applies with alarm sensors; slower cases never go faster
        assert home_interval(["pir"], False, 10) == 10
        assert home_interval([], False, 10) == HOME_INTERVAL_IDLE
        assert home_interval([], False, 120) == 120
        assert home_interval(["pir"], True, 10) == HOME_INTERVAL_PUSHED
        assert home_interval(["pir"], True, 300) == 300

    def test_hosts_base_option(self):
        assert hosts_interval(False, 15) == 15
        assert hosts_interval(True, 15) == HOSTS_INTERVAL_PUSHED

    def test_order(self):
        assert HOME_INTERVAL_ALARM < HOME_INTERVAL_IDLE < HOME_INTERVAL_PUSHED
        assert HOSTS_INTERVAL < HOSTS_INTERVAL_PUSHED


class TestBackoff:
    def test_doubles_and_caps(self):
        backoff = Backoff()
        delays = [backoff.next() for _ in range(10)]
        assert delays[0] == RECONNECT_INITIAL
        assert delays[1] == RECONNECT_INITIAL * 2
        assert max(delays) == RECONNECT_MAX
        assert delays == sorted(delays)

    def test_reset(self):
        backoff = Backoff(initial=1, maximum=8)
        assert [backoff.next() for _ in range(5)] == [1, 2, 4, 8, 8]
        backoff.reset()
        assert backoff.next() == 1


class TestUrl:
    @pytest.mark.parametrize(
        ("base", "url"),
        [
            (
                "https://box.fbxos.fr:34231/api/v6/",
                "wss://box.fbxos.fr:34231/api/v6/ws/event",
            ),
            (
                "https://box.fbxos.fr:34231/api/v6",
                "wss://box.fbxos.fr:34231/api/v6/ws/event",
            ),
            ("http://192.168.1.254/api/v8/", "ws://192.168.1.254/api/v8/ws/event"),
        ],
    )
    def test_ws_event_url(self, base, url):
        assert ws_event_url(base) == url


class TestMessages:
    def test_register_answer(self):
        assert classify_message({"action": "register", "success": True}) == MSG_REGISTER

    def test_lan_host(self):
        msg = {
            "action": "notification",
            "source": "lan_host",
            "event": "l3addr_reachable",
        }
        assert classify_message(msg) == MSG_LAN_HOST
        msg = {"action": "notification", "event": "lan_host_l3addr_unreachable"}
        assert classify_message(msg) == MSG_LAN_HOST

    def test_home(self):
        msg = {"action": "notification", "source": "home", "event": "node_changed"}
        assert classify_message(msg) == MSG_HOME
        msg = {"action": "notification", "event": "home_node_endpoint_value_changed"}
        assert classify_message(msg) == MSG_HOME

    def test_other_and_invalid(self):
        assert classify_message({"action": "notification", "source": "vm"}) == MSG_OTHER
        assert classify_message({"action": "ping"}) is None
        assert classify_message(None) is None
        assert classify_message("text") is None

    def test_event_node_id(self):
        assert event_node_id({"node_id": 287, "id": 3}) == 287
        assert event_node_id({"id": 12}) == 12
        assert event_node_id({"id": True}) is None
        assert event_node_id({"id": "12"}) is None
        assert event_node_id(None) is None

    def test_event_node_id_of_an_endpoint_value(self):
        # "id" is then the endpoint, not the node
        assert event_node_id({"id": 4, "value": True}) is None
        assert event_node_id({"node_id": 287, "id": 4, "value": True}) == 287

    def test_host_mac(self):
        assert host_mac({"l2ident": {"id": "aa:bb"}}) == "aa:bb"
        assert host_mac({"l2ident": {"id": ""}}) is None
        assert host_mac({"l2ident": None}) is None
        assert host_mac({}) is None
        assert host_mac(None) is None
