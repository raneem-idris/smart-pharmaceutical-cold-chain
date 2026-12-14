"""Pydantic models for the firmware's message and the API responses."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class FirmwareReading(BaseModel):
    """The JSON the ESP32 publishes to MQTT and POSTs on HTTP fallback (two DHT11 sensors):

        {"Time": 12.5, "T_MS": 4.2, "RH_MS": 78.0, "T_AMB": 26.1, "RH_AMB": 55.0, "Filename": "2DT"}
    """
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    time_minutes: Optional[float] = Field(None, alias="Time", ge=0)           # minutes since the ESP32 booted
    chamber_temperature: float = Field(..., alias="T_MS", ge=-40, le=85)       # cold-chamber DHT11 (°C)
    chamber_humidity: float = Field(..., alias="RH_MS", ge=0, le=100)          # cold-chamber DHT11 (%)
    ambient_temperature: Optional[float] = Field(None, alias="T_AMB", ge=-40, le=85)  # room DHT11 (°C)
    ambient_humidity: Optional[float] = Field(None, alias="RH_AMB", ge=0, le=100)     # room DHT11 (%)
    sensor_profile: Optional[str] = Field(None, alias="Filename", max_length=16)

    @model_validator(mode="after")
    def sensors_were_read(self):
        # The firmware starts with every value at 0 and keeps it there until a sensor is read.
        # 0 °C together with 0 % humidity is not a real reading (a DHT11 cannot report 0 %).
        if self.chamber_temperature == 0 and self.chamber_humidity == 0:
            raise ValueError("chamber sensor not read yet (T_MS and RH_MS are both 0)")
        return self


class TelemetryRecord(BaseModel):
    """One row of the telemetry table, as returned by the API."""
    id: int
    device_id: str
    temperature: Optional[float]                  # chamber temperature (°C)
    humidity: Optional[float]                     # chamber humidity (%)
    ambient_temperature: Optional[float]
    ambient_humidity: Optional[float]
    elapsed_minutes: Optional[float]
    sensor_profile: Optional[str]
    connection_type: str                          # MQTT or HTTP
    is_alert: bool
    recorded_at: datetime


class PredictionRecord(BaseModel):
    """One run of the ML models."""
    id: int
    device_id: str
    predicted_at: datetime
    data_until: datetime
    history_minutes: int
    product_temperature: Optional[float]
    chamber_temperature_15m: Optional[float]
    chamber_temperature_30m: Optional[float]
    is_alert: bool


class PredictionStatus(BaseModel):
    """Latest prediction, plus how much history the models have to work with."""
    prediction: Optional[PredictionRecord]
    history_minutes: int          # minutes of 5-minute history available in the last ML_HISTORY_HOURS
    full_history_minutes: int     # live history the models use in full; forecasts made with less
                                  # are completed from the training-data warm-up sample
    interval_seconds: int         # how often the predictor runs
