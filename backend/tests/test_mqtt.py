import json

from app import config
from app.mqtt_subscriber import handle_message


def test_valid_message_is_stored(repo, payload):
    assert handle_message(json.dumps(payload).encode(), repo) is True
    assert repo.rows[0]["connection_type"] == "MQTT"


def test_firmware_message_is_normalized_and_stored(repo):
    message = {
        "rfid": "A1:B2:C3:D4",
        "card_type": "MIFARE 1KB",
        "temperature": 5.2,
        "humidity": 48.5,
        "bmp_temperature": 5.4,
        "pressure": 101325,
    }

    assert handle_message(json.dumps(message).encode(), repo) is True
    assert repo.rows[0]["device_id"] == config.MQTT_DEVICE_ID
    assert repo.rows[0]["temperature"] == 5.3
    assert repo.rows[0]["pressure"] == 1013.25
    assert repo.rows[0]["connection_type"] == "MQTT"


def test_invalid_json_is_ignored(repo):
    assert handle_message(b"not json", repo) is False
    assert repo.rows == []


def test_invalid_payload_is_ignored(repo, payload):
    del payload["device_id"]
    assert handle_message(json.dumps(payload).encode(), repo) is False
    assert repo.rows == []
