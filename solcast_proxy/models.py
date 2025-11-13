"""Pydantic models for API responses."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    last_refresh: Optional[str]
    db: str


class HistoryItem(BaseModel):
    """History item."""
    key: str
    value: dict
    fetched_at: str


class HistoryResponse(BaseModel):
    """History response."""
    items: list[HistoryItem]
    next: Optional[str] = None

