"""FastAPI application."""

import asyncio
import json
import logging
import random
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, Query, HTTPException, Request
from fastapi.responses import JSONResponse

from .config import settings
from .db import (
    init_db,
    get_cache,
    upsert_cache,
    insert_history,
    get_history,
    purge_old_history,
    get_last_refresh,
    check_db_health,
)
from .client import fetch_solcast_data
from .models import HealthResponse, HistoryResponse

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Solcast Proxy", version="0.1.0")

# Global state for background tasks
_refresh_task: Optional[asyncio.Task] = None
_purge_task: Optional[asyncio.Task] = None
_last_refresh_time: Optional[datetime] = None


def _make_cache_key(site_id: str, query_params: dict) -> str:
    """Generate cache key from site_id and query params."""
    sorted_params = sorted(query_params.items())
    param_str = "&".join(f"{k}={v}" for k, v in sorted_params)
    return f"rooftop_sites/{site_id}/forecasts?{param_str}"


async def _refresh_cache() -> None:
    """Refresh cache for the configured site_id and api_key."""
    global _last_refresh_time
    if not settings.refresh_site_id or not settings.refresh_api_key:
        return

    try:
        query_params = {"format": "json", "api_key": settings.refresh_api_key}
        cache_key = _make_cache_key(settings.refresh_site_id, query_params)

        data = await fetch_solcast_data(settings.refresh_site_id, query_params)
        if data:
            value_str = json.dumps(data)
            await upsert_cache(cache_key, value_str)
            await insert_history(cache_key, value_str)
            _last_refresh_time = datetime.utcnow()
            logger.info(
                "background_refresh_success site_id=%s", settings.refresh_site_id
            )
        else:
            logger.error(
                "background_refresh_failed site_id=%s", settings.refresh_site_id
            )
    except Exception as e:
        logger.error("background_refresh_error error=%s", str(e))


async def _refresh_loop() -> None:
    """Background refresh loop with jitter."""
    while True:
        interval_seconds = settings.refresh_interval_hours * 3600
        jitter = random.uniform(0, interval_seconds * 0.1)
        await asyncio.sleep(interval_seconds + jitter)
        await _refresh_cache()


async def _purge_loop() -> None:
    """Periodic history purge loop."""
    while True:
        await asyncio.sleep(3600)
        try:
            deleted = await purge_old_history()
            if deleted > 0:
                logger.info("history_purged count=%d", deleted)
        except Exception as e:
            logger.error("history_purge_error error=%s", str(e))


@app.on_event("startup")
async def startup() -> None:
    """Initialize database and start background tasks."""
    global _refresh_task, _purge_task
    await init_db()
    logger.info("app_started")

    _purge_task = asyncio.create_task(_purge_loop())

    # Start refresh loop if configured
    if settings.refresh_site_id and settings.refresh_api_key:
        _refresh_task = asyncio.create_task(_refresh_loop())
        await _refresh_cache()
    else:
        logger.info(
            "background_refresh_disabled (refresh_site_id or refresh_api_key not configured)"
        )


@app.on_event("shutdown")
async def shutdown() -> None:
    """Cancel background tasks."""
    global _refresh_task, _purge_task
    if _refresh_task:
        _refresh_task.cancel()
    if _purge_task:
        _purge_task.cancel()
    logger.info("app_shutdown")


@app.get("/rooftop_sites/{site_id}/forecasts")
async def get_forecasts(site_id: str, request: Request) -> JSONResponse:
    """
    Get Solcast forecasts with caching.

    Mirrors the official Solcast API endpoint structure.
    Requires Bearer token in Authorization header.
    All query parameters are passed through to Solcast API.
    """
    query_params = dict(request.query_params)

    # Extract api_key from Authorization header (Bearer token)
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Authorization header with Bearer token is required",
        )

    api_key = auth_header[7:]  # Remove "Bearer " prefix
    if not api_key:
        raise HTTPException(
            status_code=401,
            detail="Authorization header with Bearer token is required",
        )

    # Ensure api_key is in query_params for Solcast API
    query_params["api_key"] = api_key

    cache_key = _make_cache_key(site_id, query_params)

    cached = await get_cache(cache_key)
    now = datetime.utcnow()

    if cached:
        value_str, fetched_at = cached
        age_hours = (now - fetched_at).total_seconds() / 3600

        if age_hours <= settings.cache_ttl_hours:
            logger.info("cache_hit site_id=%s age_hours=%.2f", site_id, age_hours)
            headers = {
                "X-Cache": "hit",
                "X-Fetched-At": fetched_at.isoformat(),
            }
            return JSONResponse(
                content=json.loads(value_str),
                headers=headers,
            )
        else:
            logger.info("cache_stale site_id=%s age_hours=%.2f", site_id, age_hours)

    data = await fetch_solcast_data(site_id, query_params)

    if data:
        value_str = json.dumps(data)
        await upsert_cache(cache_key, value_str)
        await insert_history(cache_key, value_str)
        fetched_at = datetime.utcnow()
        logger.info(
            "cache_miss site_id=%s fetched_at=%s", site_id, fetched_at.isoformat()
        )
        headers = {
            "X-Cache": "miss",
            "X-Fetched-At": fetched_at.isoformat(),
        }
        return JSONResponse(
            content=data,
            headers=headers,
        )
    else:
        if cached:
            value_str, fetched_at = cached
            age_hours = (now - fetched_at).total_seconds() / 3600
            if age_hours <= settings.max_stale_hours:
                logger.warning(
                    "serving_stale site_id=%s age_hours=%.2f", site_id, age_hours
                )
                headers = {
                    "X-Cache": "stale",
                    "X-Fetched-At": fetched_at.isoformat(),
                }
                return JSONResponse(
                    content=json.loads(value_str),
                    headers=headers,
                )

        raise HTTPException(
            status_code=503, detail="Upstream fetch failed and no cache available"
        )


@app.get("/rooftop_sites/{site_id}/forecasts/history", response_model=HistoryResponse)
async def get_forecasts_history(
    site_id: str,
    request: Request,
    limit: int = Query(
        default=100, ge=1, le=1000, description="Maximum number of items"
    ),
    since: Optional[str] = Query(default=None, description="ISO-8601 datetime"),
    until: Optional[str] = Query(default=None, description="ISO-8601 datetime"),
) -> HistoryResponse:
    """Get historical forecast data."""
    query_params = dict(request.query_params)

    # Extract api_key from Authorization header (Bearer token)
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Authorization header with Bearer token is required",
        )

    api_key = auth_header[7:]  # Remove "Bearer " prefix
    if not api_key:
        raise HTTPException(
            status_code=401,
            detail="Authorization header with Bearer token is required",
        )

    # Ensure api_key is in query_params for cache key generation
    query_params["api_key"] = api_key

    # Remove history-specific params from cache key
    history_params = {"limit", "since", "until"}
    cache_query_params = {
        k: v for k, v in query_params.items() if k not in history_params
    }
    cache_key = _make_cache_key(site_id, cache_query_params)

    since_dt = datetime.fromisoformat(since) if since else None
    until_dt = datetime.fromisoformat(until) if until else None

    items = await get_history(cache_key, limit=limit, since=since_dt, until=until_dt)

    return HistoryResponse(
        items=items,
        next=None,
    )


@app.get("/healthz", response_model=HealthResponse)
async def healthz() -> HealthResponse:
    """Health check endpoint."""
    db_ok = await check_db_health()
    last_refresh = await get_last_refresh()

    return HealthResponse(
        status="ok",
        last_refresh=last_refresh.isoformat() if last_refresh else None,
        db="ok" if db_ok else "error",
    )
