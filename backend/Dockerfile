# Built from the repository root (see docker-compose.yml: context ..), so the image
# can include db/schema.sql and the ML team's models from ml/src/models.
FROM python:3.12-slim

# LightGBM needs the OpenMP runtime.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY db/schema.sql ./db/schema.sql
COPY ml/src/models/features.py ml/src/models/predict.py ./ml/
COPY ml/src/models/saved_models ./ml/saved_models
# predict.py fills missing history from this 2-hour sample, so forecasts start at once.
COPY ml/src/models/data/warmup_seed.csv ./ml/data/warmup_seed.csv

ENV SCHEMA_PATH=/app/db/schema.sql \
    ML_DIR=/app/ml \
    PYTHONUNBUFFERED=1

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
