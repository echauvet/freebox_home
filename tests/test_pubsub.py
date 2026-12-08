"""Tests for the topic notifications (pubsub.py)."""

from freebox_home.pubsub import PubSub, changed_keys, host_topic, node_topic


class Entity:
    """Stand-in for an HA entity: counts its state writes."""

    def __init__(self):
        self.writes = 0

    def write(self):
        self.writes += 1


def test_only_subscribers_of_published_topics_are_called():
    bus = PubSub()
    shutter, sensor = Entity(), Entity()
    bus.subscribe(node_topic(287), shutter.write)
    bus.subscribe(node_topic(12), sensor.write)
    bus.publish(node_topic(287))
    assert (shutter.writes, sensor.writes) == (1, 0)


def test_listener_called_once_even_with_several_topics():
    bus = PubSub()
    entity = Entity()
    # two distinct bound method objects, equal to each other
    bus.subscribe("availability", entity.write)
    bus.subscribe(node_topic(1), entity.write)
    bus.publish("availability", node_topic(1))
    assert entity.writes == 1


def test_unsubscribe():
    bus = PubSub()
    entity = Entity()
    unsubscribe = bus.subscribe("wifi", entity.write)
    unsubscribe()
    unsubscribe()  # idempotent
    bus.publish("wifi")
    assert entity.writes == 0
    assert bus.topics() == []


def test_unsubscribe_during_publish():
    bus = PubSub()
    calls = []
    unsubscribe = None

    def first():
        calls.append("first")
        unsubscribe()

    unsubscribe = bus.subscribe("t", first)
    bus.subscribe("t", lambda: calls.append("second"))
    bus.publish("t")
    assert calls == ["first", "second"]
    bus.publish("t")
    assert calls == ["first", "second", "second"]


def test_failing_listener_does_not_stop_others():
    bus = PubSub()
    entity = Entity()

    def broken():
        raise RuntimeError("boom")

    bus.subscribe("t", broken)
    bus.subscribe("t", entity.write)
    bus.publish("t")
    assert entity.writes == 1


def test_publish_everything():
    bus = PubSub()
    a, b = Entity(), Entity()
    bus.subscribe("x", a.write)
    bus.subscribe("y", b.write)
    bus.subscribe("z", a.write)
    bus.publish_everything()
    assert (a.writes, b.writes) == (1, 1)


def test_unknown_topic_is_a_no_op():
    PubSub().publish("nobody")


class TestChangedKeys:
    def test_changes(self):
        before = {"a": 1, "b": 2, "c": 3}
        after = {"a": 1, "b": 20, "d": 4}
        assert changed_keys(before, after) == {"b", "c", "d"}

    def test_no_change(self):
        assert changed_keys({"a": (1, 2)}, {"a": (1, 2)}) == set()

    def test_empty(self):
        assert changed_keys({}, {}) == set()


def test_topic_names():
    assert node_topic(287) == "node:287"
    assert host_topic("aa:bb") == "host:aa:bb"
    assert node_topic(1) != host_topic("1")
