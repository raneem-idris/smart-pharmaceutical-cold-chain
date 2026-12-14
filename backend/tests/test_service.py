import pytest
from pydantic import ValidationError

from app import config
from app.schemas import FirmwareReading
from app.service import is_out_of_range, save_reading, to_row


@pytest.mark.parametrize("temp, alert", [(1.9, True), (2.0, False), (5.0, False), (17.9, False), (18.0, False), (18.1, True)])
def test_normal_range_is_2_to_18_degrees(temp, alert):
    assert is_out_of_range(temp) is alert


def test_firmware_message_maps_to_table_row(firmware_message):
    row = to_row(FirmwareReading.model_validate(firmware_message), "VAULT_FRIDGE_01", "MQTT")
    assert row == {
        "device_id": "VAULT_FRIDGE_01",
        "temperature": 4.2,
        "humidity": 78.0,
        "ambient_temperature": 26.1,
        "ambient_humidity": 55.0,
        "elapsed_minutes": 12.5,
        "sensor_profile": "2DT",
        "connection_type": "MQTT",
        "is_alert": False,
    }


def test_values_are_rounded_to_2_decimals(firmware_message):
    firmware_message["T_MS"] = 4.23456
    assert to_row(FirmwareReading.model_validate(firmware_message), "X", "MQTT")["temperature"] == 4.23


@pytest.mark.parametrize("chamber, alert", [(1.5, True), (2.0, False), (18.0, False), (19.2, True)])
def test_alert_uses_chamber_not_room_temperature(firmware_message, repo, chamber, alert):
    firmware_message["T_MS"] = chamber           # the room stays at 26.1 °C and must not trigger alerts
    stored = save_reading(FirmwareReading.model_validate(firmware_message), repo, "MQTT")
    assert stored["is_alert"] is alert


def test_default_device_id(firmware_message, repo):
    stored = save_reading(FirmwareReading.model_validate(firmware_message), repo, "HTTP")
    assert stored["device_id"] == config.MQTT_DEVICE_ID


def test_room_sensor_is_optional():
    reading = FirmwareReading.model_validate({"T_MS": 5.0, "RH_MS": 70.0})
    assert reading.ambient_temperature is None and reading.ambient_humidity is None


@pytest.mark.parametrize("changes", [
    {"T_MS": 0, "RH_MS": 0},          # sent before the first sensor read
    {"T_MS": 120},                    # impossible temperature
    {"RH_MS": 150},                   # impossible humidity
    {"T_AMB": -60},                   # impossible room temperature
    {"Time": -1},                     # negative uptime
])
def test_invalid_readings_are_rejected(firmware_message, changes):
    firmware_message.update(changes)
    with pytest.raises(ValidationError):
        FirmwareReading.model_validate(firmware_message)


def test_missing_chamber_values_are_rejected():
    with pytest.raises(ValidationError):
        FirmwareReading.model_validate({"T_AMB": 26.0, "RH_AMB": 55.0})
