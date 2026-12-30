"""Tests for logic/nodes.py: interpretation of Freebox Home node data."""

from freebox_home.logic.nodes import (
    CoverMotion,
    Reaction,
    alarm_state,
    binary_state,
    cover_position,
    direct_endpoint_id,
    endpoint_value,
    find_endpoint,
    find_endpoint_id,
    freebox_to_ha_position,
    ha_to_freebox_position,
    keyfob_last_action,
    node_firmware,
    node_label,
    node_manufacturer_model,
    node_signature,
    partition_free_percent,
    position_reached,
    rate_to_kilobytes,
)
import pytest

SHUTTER = {
    "id": 287,
    "label": " Cuisine ",
    "category": "shutter",
    "type": {"inherit": "node::ios"},
    "props": {"FwVersion": "1.2"},
    "show_endpoints": [
        {"id": 1, "name": "position_set", "ep_type": "signal", "value": 0},
        {"id": 2, "name": "position_set", "ep_type": "slot", "value": 0},
        {"id": 3, "name": "stop", "ep_type": "slot"},
    ],
}


class TestEndpoints:
    def test_find_endpoint_id_by_type(self):
        eps = SHUTTER["show_endpoints"]
        assert find_endpoint_id(eps, "signal", "position_set") == 1
        assert find_endpoint_id(eps, "slot", "position_set") == 2
        assert find_endpoint_id(eps, "slot", "missing") is None
        assert find_endpoint_id(None, "slot", "stop") is None

    def test_endpoint_value(self):
        assert endpoint_value(SHUTTER, 1) == 0
        assert endpoint_value(SHUTTER, 3) is None  # no value key
        assert endpoint_value(SHUTTER, 99) is None
        assert endpoint_value(SHUTTER, None) is None
        assert endpoint_value(None, 1) is None
        assert endpoint_value({"id": 1}, 1) is None  # no show_endpoints
        assert endpoint_value({"show_endpoints": None}, 1) is None

    def test_find_endpoint(self):
        assert find_endpoint(SHUTTER, 2)["ep_type"] == "slot"
        assert find_endpoint(SHUTTER, 42) is None

    def test_signature_changes_with_values_only(self):
        moved = {
            **SHUTTER,
            "show_endpoints": [
                {**SHUTTER["show_endpoints"][0], "value": 50},
                *SHUTTER["show_endpoints"][1:],
            ],
        }
        assert node_signature(SHUTTER) == node_signature(dict(SHUTTER))
        assert node_signature(SHUTTER) != node_signature(moved)
        assert node_signature(None) == ()
        assert node_signature({}) == ()


class TestNodeInfo:
    def test_label_stripped(self):
        assert node_label(SHUTTER) == "Cuisine"

    def test_label_fallback(self):
        assert node_label({"id": 5}) == "Node 5"

    def test_somfy_io(self):
        assert node_manufacturer_model(SHUTTER) == ("Somfy", "IOHome")

    def test_somfy_rts(self):
        assert node_manufacturer_model({"type": {"inherit": "node::rts"}}) == (
            "Somfy",
            "RTS",
        )

    def test_freebox_known_category(self):
        assert node_manufacturer_model({"category": "pir"}) == (
            "Freebox SAS",
            "F-HAPIR01A",
        )

    def test_unknown_category_used_as_model(self):
        assert node_manufacturer_model({"category": "basic_shutter"}) == (
            "Freebox SAS",
            "basic_shutter",
        )

    def test_firmware(self):
        assert node_firmware(SHUTTER) == "1.2"
        assert node_firmware({"props": None}) is None


class TestCoverPosition:
    @pytest.mark.parametrize(
        ("freebox", "ha"),
        [(0, 100), (100, 0), (25, 75), (49.6, 50), (-5, 100), (130, 0)],
    )
    def test_freebox_to_ha(self, freebox, ha):
        assert freebox_to_ha_position(freebox) == ha

    @pytest.mark.parametrize("bad", [None, "50", True, {}])
    def test_freebox_to_ha_unknown(self, bad):
        assert freebox_to_ha_position(bad) is None

    @pytest.mark.parametrize(
        ("ha", "freebox"), [(0, 100), (100, 0), (50, 50), (120, 0), (-3, 100)]
    )
    def test_ha_to_freebox(self, ha, freebox):
        assert ha_to_freebox_position(ha) == freebox

    def test_round_trip(self):
        for pos in range(101):
            assert freebox_to_ha_position(ha_to_freebox_position(pos)) == pos

    def test_position_reached(self):
        assert position_reached(50, 50)
        assert position_reached(49, 50)
        assert not position_reached(47, 50)
        assert not position_reached(None, 50)


class TestSensors:
    def test_binary_state(self):
        assert binary_state(True) is True
        assert binary_state(0) is False
        assert binary_state(None) is None
        # 'trigger' signal: True at rest, False on detection
        assert binary_state(True, inverted=True) is False
        assert binary_state(False, inverted=True) is True
        assert binary_state(None, inverted=True) is None

    @pytest.mark.parametrize(
        ("freebox", "ha"),
        [
            ("idle", "disarmed"),
            ("alarm1_arming", "arming"),
            ("alarm1_armed", "armed_away"),
            ("alarm2_armed", "armed_home"),
            ("alert", "triggered"),
            ("unexpected", None),
            (None, None),
            (3, None),
        ],
    )
    def test_alarm_state(self, freebox, ha):
        assert alarm_state(freebox) == ha

    def test_keyfob(self):
        def ep(*values):
            return {"history": [{"value": v} for v in values]}

        assert keyfob_last_action(ep(1, 2)) == "alarm_off"
        assert keyfob_last_action(ep(3)) == "alarm_2_on"
        assert keyfob_last_action(ep(0)) is None  # used to return "not_used"
        assert keyfob_last_action(ep(9)) is None  # used to crash
        assert keyfob_last_action(ep("x")) is None
        assert keyfob_last_action({"history": []}) is None
        assert keyfob_last_action({"history": ["bad"]}) is None
        assert keyfob_last_action(None) is None

    def test_partition_free_percent(self):
        disk = {
            "partitions": [
                {"id": 1, "total_bytes": 200, "free_bytes": 50},
                {"id": 2, "total_bytes": 0, "free_bytes": 0},  # RAID member
            ]
        }
        assert partition_free_percent(disk, 1) == 25
        assert partition_free_percent(disk, 2) == 0
        assert partition_free_percent(disk, 3) is None
        assert partition_free_percent(None, 1) is None

    def test_rate(self):
        assert rate_to_kilobytes(12345) == 12.35
        assert rate_to_kilobytes(None) is None  # used to crash
        assert rate_to_kilobytes("1") is None


class TestDeviceRegistryText:
    """The device registry rejects non-string fields (HA 2026: 'must be a string')."""

    def test_as_text(self):
        from freebox_home.logic.nodes import as_text

        assert as_text(7) == "7"
        assert as_text(" 1.2 ") == "1.2"
        assert as_text("") is None
        assert as_text(None) is None

    def test_numeric_firmware_becomes_string(self):
        assert node_firmware({"props": {"FwVersion": 7}}) == "7"

    def test_model_is_string_or_none(self):
        assert node_manufacturer_model({"category": 12}) == ("Freebox SAS", "12")
        assert node_manufacturer_model({}) == ("Freebox SAS", None)


def test_signature_follows_keyfob_history():
    """A keyfob press may only add a history entry: it must count as a change."""
    keyfob = {
        "show_endpoints": [
            {"id": 1, "value": 2, "history": [{"value": 2, "timestamp": 1}]}
        ]
    }
    pressed = {
        "show_endpoints": [
            {"id": 1, "value": 2, "history": [{"value": 2, "timestamp": 9}]}
        ]
    }
    assert node_signature(keyfob) != node_signature(pressed)
    assert node_signature(
        {"show_endpoints": [{"id": 1, "history": []}]}
    ) == node_signature({"show_endpoints": [{"id": 1}]})


def test_is_io_homecontrol():
    from freebox_home.logic.nodes import is_io_homecontrol

    assert is_io_homecontrol({"type": {"inherit": "node::ios"}})
    assert not is_io_homecontrol({"type": {"inherit": "node::rts"}})
    assert not is_io_homecontrol({"type": None})
    assert not is_io_homecontrol(None)


def test_direct_endpoint_id():
    state = {"id": 5, "name": "state", "ep_type": "signal"}
    position = {"id": 1, "name": "position_set", "ep_type": "signal"}
    # The alarm declares its state in its type, even when it is not shown
    alarm = {"category": "alarm", "type": {"endpoints": [state]}}
    assert direct_endpoint_id(alarm) == 5
    assert (
        direct_endpoint_id({"category": "shutter", "show_endpoints": [position]}) == 1
    )
    assert direct_endpoint_id({"category": "pir", "show_endpoints": [position]}) is None
    assert direct_endpoint_id(None) is None


def test_cover_position():
    assert cover_position(SHUTTER) == 100
    assert cover_position({**SHUTTER, "category": "pir"}) is None
    assert cover_position({"category": "opener"}) is None
    assert cover_position(None) is None


def moving(position, target, now=0):
    motion = CoverMotion(position=position)
    motion.command(now, target)
    return motion


class TestCoverMotion:
    def test_recorded_close(self):
        """Positions of a real io shutter (2026-12-15), polled every 3 s."""
        motion = moving(100, 0)
        assert motion.direction == -1 and motion.reaction is Reaction.IGNORED
        positions = [93, 81, 69, 56, 44, 32, 23, 13, 8, 4]
        for step, position in enumerate(positions):
            motion.update(4 + 3 * step, position)
            assert motion.direction == -1 and not motion.settled
        motion.update(34, 1)
        motion.update(37, 0)
        assert motion.direction == 0 and motion.settled
        assert motion.reaction is Reaction.MOVED

    def test_recorded_echoes_are_false_positions(self):
        """Really closed, asked 0 after 40: 100 then 40 reported (2026-12-26)."""
        motion = moving(0, 0)
        motion.update(0.4, 100)
        assert motion.echoed and motion.reaction is Reaction.FALSE_POSITION
        motion.command(18, 0)
        assert motion.reaction is Reaction.IGNORED  # nothing reported yet
        motion.update(18.4, 40)
        assert motion.echoed and motion.direction == -1
        assert motion.reaction is Reaction.FALSE_POSITION

    def test_echo_of_the_target_tells_nothing(self):
        motion = moving(100, 0)
        motion.update(0.3, 0)
        assert motion.direction == -1  # may still travel
        assert not motion.settled and motion.reaction is None

    def test_real_positions_after_an_echo(self):
        motion = moving(100, 0)
        motion.update(0.3, 0)
        motion.update(12, 80)  # back from the echo: not opening
        assert motion.direction == -1 and not motion.travelled
        motion.update(15, 69)
        assert motion.direction == -1 and motion.reaction is Reaction.MOVED

    def test_position_only_reported_at_the_end(self):
        motion = moving(100, 40)
        motion.update(15, 40)
        assert (
            motion.settled
            and motion.direction == 0
            and motion.reaction is Reaction.MOVED
        )

    def test_already_at_target_or_unknown_position(self):
        assert moving(40, 41).direction == 0
        assert moving(40, 41).reaction is None
        assert moving(None, 100).direction == 0

    def test_moved_by_a_remote(self):
        motion = CoverMotion(position=20)
        motion.update(5, 25)
        assert motion.direction == 1
        motion.update(8, 15)
        assert motion.direction == -1 and motion.reaction is Reaction.MOVED
        motion.finish()
        assert motion.direction == 0
        motion.update(100, 100)  # already at the end stop
        assert motion.direction == 0

    def test_unknown_or_same_position_changes_nothing(self):
        motion = moving(50, 0)
        for position in (50, None, 40):
            motion.update(3, position)
        assert motion.direction == -1 and not motion.travelled

    def test_stop_ignores_the_last_positions(self):
        motion = moving(100, 0)
        motion.update(5, 80)
        motion.stop()
        motion.update(8, 76)
        assert motion.direction == 0 and motion.position == 76
        motion.command(20, 0)
        motion.update(23, 70)
        assert motion.direction == -1 and motion.travelled
