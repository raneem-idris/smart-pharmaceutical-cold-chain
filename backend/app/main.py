"""FastAPI application entry point.

Run locally:  uvicorn app.main:app --reload   (from the backend/ folder)
API docs:     http://localhost:8000/docs
"""
import logging
from contextlib import asynccontextmanager

import psycopg
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .db import ensure_schema, get_repo
from .routers import predictions, telemetry

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create or upgrade the tables. If the database is down, the API still starts
    # and /health reports it; the schema is applied again on the next start.
    if not ensure_schema(retries=5):
        log.error("Could not apply db/schema.sql: database unreachable. Start PostgreSQL and restart the API.")
    yield


app = FastAPI(title="Cold-Chain Warehouse Backend", version="0.2.0", lifespan=lifespan)

# The React dashboard runs on a different port during development.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(telemetry.router)
app.include_router(predictions.router)


@app.exception_handler(psycopg.OperationalError)
def database_unavailable(request: Request, exc: psycopg.OperationalError):
    log.error("Database unavailable: %s", str(exc).splitlines()[0])
    return JSONResponse(
        status_code=503,
        content={"detail": "Database unavailable. Check that PostgreSQL is running and DATABASE_URL is correct."},
    )


@app.get("/health", tags=["health"])
def health(repo=Depends(get_repo)):
    try:
        repo.ping()
        database = "ok"
    except Exception:
        database = "unreachable"
    return {"status": "ok", "database": database}
