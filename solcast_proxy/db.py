"""SQLite database operations with aiosqlite."""

import aiosqlite
import json
from datetime import datetime, timedelta
from typing import Optional
import logging

from .config import settings

logger = logging.getLogger(__name__)


async def init_db() -> None:
    """Initialize database and create tables."""
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS cache (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                fetched_at DATETIME NOT NULL
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS cache_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                fetched_at DATETIME NOT NULL
            )
            """
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_cache_history_key_fetched ON cache_history(key, fetched_at)"
        )
        await db.commit()
        logger.info("db_path=%s initialized", settings.db_path)


async def get_cache(key: str) -> Optional[tuple[str, datetime]]:
    """Get cached value and timestamp by key."""
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT value, fetched_at FROM cache WHERE key = ?", (key,)) as cursor:
            row = await cursor.fetchone()
            if row:
                fetched_at = datetime.fromisoformat(row["fetched_at"])
                return row["value"], fetched_at
            return None


async def upsert_cache(key: str, value: str) -> None:
    """Upsert cache entry."""
    fetched_at = datetime.utcnow().isoformat()
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(
            "INSERT OR REPLACE INTO cache (key, value, fetched_at) VALUES (?, ?, ?)",
            (key, value, fetched_at),
        )
        await db.commit()


async def insert_history(key: str, value: str) -> None:
    """Insert entry into history table."""
    fetched_at = datetime.utcnow().isoformat()
    async with aiosqlite.connect(settings.db_path) as db:
        await db.execute(
            "INSERT INTO cache_history (key, value, fetched_at) VALUES (?, ?, ?)",
            (key, value, fetched_at),
        )
        await db.commit()


async def get_history(key: str, limit: int = 100, since: Optional[datetime] = None, until: Optional[datetime] = None) -> list[dict]:
    """Get history entries for a key with optional filters."""
    query = "SELECT key, value, fetched_at FROM cache_history WHERE key = ?"
    params: list = [key]
    
    if since:
        query += " AND fetched_at >= ?"
        params.append(since.isoformat())
    if until:
        query += " AND fetched_at <= ?"
        params.append(until.isoformat())
    
    query += " ORDER BY fetched_at DESC LIMIT ?"
    params.append(limit)
    
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(query, params) as cursor:
            rows = await cursor.fetchall()
            return [
                {
                    "key": row["key"],
                    "value": json.loads(row["value"]),
                    "fetched_at": row["fetched_at"],
                }
                for row in rows
            ]


async def purge_old_history() -> int:
    """Purge history entries older than retention period. Returns count deleted."""
    cutoff = (datetime.utcnow() - timedelta(days=settings.history_retention_days)).isoformat()
    async with aiosqlite.connect(settings.db_path) as db:
        cursor = await db.execute("DELETE FROM cache_history WHERE fetched_at < ?", (cutoff,))
        await db.commit()
        return cursor.rowcount


async def get_last_refresh() -> Optional[datetime]:
    """Get the most recent cache fetch timestamp."""
    async with aiosqlite.connect(settings.db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT MAX(fetched_at) as last_refresh FROM cache") as cursor:
            row = await cursor.fetchone()
            if row and row["last_refresh"]:
                return datetime.fromisoformat(row["last_refresh"])
            return None


async def check_db_health() -> bool:
    """Check if database is accessible."""
    try:
        async with aiosqlite.connect(settings.db_path) as db:
            await db.execute("SELECT 1")
            return True
    except Exception as e:
        logger.error("db_check_failed error=%s", str(e))
        return False

