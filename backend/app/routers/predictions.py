"""ML prediction endpoints for the dashboard."""
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, Query

from .. import config
from ..db import get_repo
from ..schemas import PredictionRecord, PredictionStatus

router = APIRouter(prefix="/api/v1/predictions", tags=["predictions"])


@router.get("/latest", response_model=PredictionStatus,
            summary="Latest ML prediction and how much history the models have")
def get_latest_prediction(device_id: Optional[str] = None, repo=Depends(get_repo)):
    device = device_id or config.MQTT_DEVICE_ID
    since = datetime.now(timezone.utc) - timedelta(hours=config.ML_HISTORY_HOURS)
    return {
        "prediction": repo.latest_prediction(device),
        "history_minutes": repo.history_minutes(device, since, config.ML_BIN_MINUTES),
        "full_history_minutes": config.ML_FULL_HISTORY_MINUTES,
        "interval_seconds": config.PREDICT_INTERVAL_S,
    }


@router.get("", response_model=List[PredictionRecord], summary="Prediction history, newest first")
def get_prediction_history(
    device_id: Optional[str] = None,
    start: Optional[datetime] = Query(None, alias="from"),
    limit: int = Query(500, ge=1, le=5000),
    repo=Depends(get_repo),
):
    return repo.prediction_history(device_id=device_id, start=start, limit=limit)
