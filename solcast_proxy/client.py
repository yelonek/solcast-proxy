"""HTTP client for Solcast API with retries and backoff."""

import httpx
import asyncio
import logging
from typing import Any, Optional
from urllib.parse import urlencode

from .config import settings

logger = logging.getLogger(__name__)


async def fetch_solcast_data(query_params: Optional[dict[str, Any]] = None) -> Optional[dict]:
    """
    Fetch data from Solcast API with retries and exponential backoff.
    
    Args:
        query_params: Additional query parameters to pass through
        
    Returns:
        Full upstream JSON response or None on failure
    """
    params = {
        "format": "json",
        "api_key": settings.solcast_api_key,
    }
    if query_params:
        params.update(query_params)
    
    url = f"{settings.solcast_url}?{urlencode(params)}"
    
    timeout = httpx.Timeout(settings.http_timeout_s, connect=5.0)
    max_retries = settings.http_retries
    
    for attempt in range(max_retries):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                start_time = asyncio.get_event_loop().time()
                response = await client.get(url)
                latency_ms = (asyncio.get_event_loop().time() - start_time) * 1000
                
                if response.status_code == 200:
                    logger.info("upstream_fetch_success attempt=%d latency_ms=%.1f", attempt + 1, latency_ms)
                    return response.json()
                else:
                    logger.warning("upstream_fetch_failed status=%d attempt=%d", response.status_code, attempt + 1)
                    if attempt < max_retries - 1:
                        await asyncio.sleep(2 ** attempt)
                    else:
                        return None
        except httpx.TimeoutException:
            logger.warning("upstream_fetch_timeout attempt=%d", attempt + 1)
            if attempt < max_retries - 1:
                await asyncio.sleep(2 ** attempt)
            else:
                return None
        except Exception as e:
            logger.error("upstream_fetch_error error=%s attempt=%d", str(e), attempt + 1)
            if attempt < max_retries - 1:
                await asyncio.sleep(2 ** attempt)
            else:
                return None
    
    return None

