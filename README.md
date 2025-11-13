# Solcast Proxy Cache Service

FastAPI service that proxies Solcast forecasts with SQLite-backed caching, automatic background refresh, and historical data storage.

## Features

- **Caching**: SQLite-backed cache with configurable TTL
- **Background refresh**: Automatic periodic updates with jitter
- **Stale serving**: Serves stale cache on upstream failures (up to max stale hours)
- **History**: Stores all successful fetches for historical analysis
- **Health checks**: `/healthz` endpoint for monitoring

## Quick Start

### Local Development

1. Install dependencies:
```bash
uv sync
```

2. Create `.env` file:
```bash
cp .env.example .env
# Edit .env and set SOLCAST_API_KEY
```

3. Run the service:
```bash
uvicorn solcast_proxy.app:app --reload
```

### Docker Compose

1. Create `.env` file:
```bash
cp .env.example .env
# Edit .env and set SOLCAST_API_KEY
```

2. Start the service:
```bash
docker-compose up -d
```

3. Check health:
```bash
curl http://localhost:8000/healthz
```

## API Endpoints

### GET `/forecasts`

Get Solcast forecasts with caching. Query parameters are passed through to Solcast API.

**Response headers:**
- `X-Cache`: `hit`, `miss`, or `stale`
- `X-Fetched-At`: ISO-8601 timestamp

**Example:**
```bash
curl http://localhost:8000/forecasts
```

### GET `/forecasts/history`

Get historical forecast data.

**Query parameters:**
- `limit` (default: 100, max: 1000): Maximum number of items
- `since` (optional): ISO-8601 datetime (inclusive)
- `until` (optional): ISO-8601 datetime (inclusive)

**Example:**
```bash
curl "http://localhost:8000/forecasts/history?limit=50&since=2024-01-01T00:00:00"
```

### GET `/healthz`

Health check endpoint.

**Response:**
```json
{
  "status": "ok",
  "last_refresh": "2024-01-01T12:00:00",
  "db": "ok"
}
```

## Configuration

Environment variables (see `.env.example`):

- `SOLCAST_API_KEY` (required): Your Solcast API key
- `SOLCAST_URL` (default: standard Solcast URL)
- `REFRESH_INTERVAL_HOURS` (default: 4): Background refresh interval
- `CACHE_TTL_HOURS` (default: 4): Cache TTL for fresh data
- `MAX_STALE_HOURS` (default: 24): Maximum age to serve stale cache
- `DB_PATH` (default: `/data/cache.db`): SQLite database path
- `HTTP_TIMEOUT_S` (default: 15): HTTP request timeout
- `HTTP_RETRIES` (default: 3): Number of retry attempts
- `HISTORY_RETENTION_DAYS` (default: 30): Days to keep history

## Publishing to GitHub Container Registry

1. Build the image:
```bash
docker build -t ghcr.io/YOUR_USERNAME/solcast-proxy:latest .
```

2. Login to GHCR:
```bash
echo $GITHUB_TOKEN | docker login ghcr.io -u YOUR_USERNAME --password-stdin
```

3. Push the image:
```bash
docker push ghcr.io/YOUR_USERNAME/solcast-proxy:latest
```

4. Use in docker-compose:
```yaml
services:
  solcast-proxy:
    image: ghcr.io/YOUR_USERNAME/solcast-proxy:latest
    # ... rest of config
```

## Architecture

- **FastAPI**: Web framework
- **SQLite + aiosqlite**: Cache and history storage
- **httpx**: Async HTTP client with retries
- **pydantic-settings**: Configuration management

The service runs with a single worker due to SQLite write limitations. For scaling, consider migrating to Postgres.

