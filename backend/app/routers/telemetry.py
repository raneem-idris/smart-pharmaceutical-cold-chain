"""Telemetry endpoints: the firmware's HTTP fallback and read access for the dashboard."""
import hmac
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status

from .. import config
from ..db import get_repo
from ..schemas import FirmwareReading, TelemetryRecord
from ..service import save_reading

router = APIRouter(prefix="/api/v1/telemetry", tags=["telemetry"])


def require_firmware_key(x_api_key: Optional[str] = Header(None)) -> None:
    """Checked only when FIRMWARE_API_KEY is set (the current firmware sends no key)."""
    if config.FIRMWARE_API_KEY and (not x_api_key or not hmac.compare_digest(x_api_key, config.FIRMWARE_API_KEY)):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing API key")


@router.post(
    "/device",
    response_model=TelemetryRecord,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_firmware_key)],
    summary="HTTP fallback for the firmware: the same JSON it publishes to MQTT",
)
def post_reading(reading: FirmwareReading, repo=Depends(get_repo)):
    return save_reading(reading, repo, connection_type="HTTP")


@router.get("/latest", response_model=Optional[TelemetryRecord], summary="Most recent reading")
def get_latest(device_id: Optional[str] = None, repo=Depends(get_repo)):
    return repo.latest(device_id)


@router.get("", response_model=List[TelemetryRecord], summary="Reading history, newest first")
def get_history(
    device_id: Optional[str] = None,
    start: Optional[datetime] = Query(None, alias="from"),
    end: Optional[datetime] = Query(None, alias="to"),
    limit: int = Query(500, ge=1, le=5000),
    bucket: Optional[int] = Query(None, ge=1, le=86400,
                                  description="Average readings into buckets of this many seconds"),
    repo=Depends(get_repo),
):
    return repo.history(device_id=device_id, start=start, end=end, limit=limit, bucket_seconds=bucket)
