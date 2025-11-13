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


def _make_cache_key(query_params: dict) -> str:
    """Generate cache key from URL and query params."""
    sorted_params = sorted(query_params.items())
    param_str = "&".join(f"{k}={v}" for k, v in sorted_params)
    return f"{settings.solcast_url}?{param_str}"


async def _refresh_cache() -> None:
    """Refresh cache for the configured Solcast URL."""
    global _last_refresh_time
    try:
        query_params = {"format": "json"}
        cache_key = _make_cache_key(query_params)
        
        data = await fetch_solcast_data()
        if data:
            value_str = json.dumps(data)
            await upsert_cache(cache_key, value_str)
            await insert_history(cache_key, value_str)
            _last_refresh_time = datetime.utcnow()
            logger.info("background_refresh_success")
        else:
            logger.error("background_refresh_failed")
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
    
    _refresh_task = asyncio.create_task(_refresh_loop())
    _purge_task = asyncio.create_task(_purge_loop())
    
    await _refresh_cache()


@app.on_event("shutdown")
async def shutdown() -> None:
    """Cancel background tasks."""
    global _refresh_task, _purge_task
    if _refresh_task:
        _refresh_task.cancel()
    if _purge_task:
        _purge_task.cancel()
    logger.info("app_shutdown")


@app.get("/forecasts")
async def get_forecasts(request: Request) -> JSONResponse:
    """
    Get Solcast forecasts with caching.
    
    Query parameters are passed through to Solcast API.
    Always uses format=json and injects api_key from env.
    """
    query_params = dict(request.query_params)
    query_params["format"] = "json"
    cache_key = _make_cache_key(query_params)
    
    cached = await get_cache(cache_key)
    now = datetime.utcnow()
    
    if cached:
        value_str, fetched_at = cached
        age_hours = (now - fetched_at).total_seconds() / 3600
        
        if age_hours <= settings.cache_ttl_hours:
            logger.info("cache_hit age_hours=%.2f", age_hours)
            headers = {
                "X-Cache": "hit",
                "X-Fetched-At": fetched_at.isoformat(),
            }
            return JSONResponse(
                content=json.loads(value_str),
                headers=headers,
            )
        else:
            logger.info("cache_stale age_hours=%.2f", age_hours)
    
    data = await fetch_solcast_data(query_params)
    
    if data:
        value_str = json.dumps(data)
        await upsert_cache(cache_key, value_str)
        await insert_history(cache_key, value_str)
        fetched_at = datetime.utcnow()
        logger.info("cache_miss fetched_at=%s", fetched_at.isoformat())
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
                logger.warning("serving_stale age_hours=%.2f", age_hours)
                headers = {
                    "X-Cache": "stale",
                    "X-Fetched-At": fetched_at.isoformat(),
                }
                return JSONResponse(
                    content=json.loads(value_str),
                    headers=headers,
                )
        
        raise HTTPException(status_code=503, detail="Upstream fetch failed and no cache available")


@app.get("/forecasts/history", response_model=HistoryResponse)
async def get_forecasts_history(
    limit: int = Query(default=100, ge=1, le=1000, description="Maximum number of items"),
    since: Optional[str] = Query(default=None, description="ISO-8601 datetime"),
    until: Optional[str] = Query(default=None, description="ISO-8601 datetime"),
) -> HistoryResponse:
    """Get historical forecast data."""
    query_params = {"format": "json"}
    cache_key = _make_cache_key(query_params)
    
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

