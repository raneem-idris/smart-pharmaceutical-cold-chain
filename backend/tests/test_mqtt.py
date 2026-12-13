import json

import pytest

from app import config
from app.mqtt_subscriber import handle_message


def test_firmware_message_is_stored(repo, firmware_message):
    assert handle_message(json.dumps(firmware_message).encode(), repo) is True
    row = repo.rows[0]
    assert row["device_id"] == config.MQTT_DEVICE_ID
    assert row["temperature"] == 4.2
    assert row["ambient_temperature"] == 26.1
    assert row["connection_type"] == "MQTT"
    assert row["is_alert"] is False


def test_message_before_first_sensor_read_is_skipped(repo, firmware_message):
    firmware_message.update({"T_MS": 0, "RH_MS": 0})
    assert handle_message(json.dumps(firmware_message).encode(), repo) is False
    assert repo.rows == []


def test_invalid_json_is_ignored(repo):
    assert handle_message(b"not json", repo) is False
    assert repo.rows == []


@pytest.mark.parametrize("message", [
    {"temperature": 5.2, "humidity": 48.5},          # not the firmware's format
    {"T_MS": 120, "RH_MS": 50},                      # impossible temperature
    [1, 2, 3],                                       # not an object
])
def test_invalid_messages_are_ignored(repo, message):
    assert handle_message(json.dumps(message).encode(), repo) is False
    assert repo.rows == []
