"""Reading processing shared by the MQTT subscriber and the HTTP fallback endpoint,
so a reading is stored the same way whichever transport it arrived on.
"""
from typing import Optional

from . import config
from .schemas import FirmwareReading


def is_out_of_range(temperature: Optional[float]) -> bool:
    """True when the temperature is outside the normal range (TEMP_MIN_C to TEMP_MAX_C, 2–18 °C by default)."""
    if temperature is None:
        return False
    return temperature < config.TEMP_MIN_C or temperature > config.TEMP_MAX_C


def _round(value: Optional[float]) -> Optional[float]:
    return None if value is None else round(value, 2)


def to_row(reading: FirmwareReading, device_id: str, connection_type: str) -> dict:
    """Firmware reading -> telemetry row. The chamber temperature is the one checked for alerts."""
    chamber = round(reading.chamber_temperature, 2)
    return {
        "device_id": device_id,
        "temperature": chamber,
        "humidity": round(reading.chamber_humidity, 2),
        "ambient_temperature": _round(reading.ambient_temperature),
        "ambient_humidity": _round(reading.ambient_humidity),
        "elapsed_minutes": _round(reading.time_minutes),
        "sensor_profile": reading.sensor_profile,
        "connection_type": connection_type,
        "is_alert": is_out_of_range(chamber),
    }


def save_reading(reading: FirmwareReading, repo, connection_type: str, device_id: Optional[str] = None) -> dict:
    """Store one reading. Returns the stored row."""
    return repo.insert(to_row(reading, device_id or config.MQTT_DEVICE_ID, connection_type))
