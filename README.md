# Solcast Proxy Cache Service

FastAPI service that proxies Solcast forecasts with SQLite-backed caching and historical data storage. The proxy mirrors the official Solcast API endpoint structure exactly, requiring clients to provide their own API keys.

## Features

- **Caching**: SQLite-backed cache with configurable TTL
- **Transparent proxy**: Mirrors official Solcast API endpoint structure
- **Client API keys**: Clients provide their own API keys (no proxy configuration needed)
- **Stale serving**: Serves stale cache on upstream failures (up to max stale hours)
- **History**: Stores all successful fetches for historical analysis
- **Health checks**: `/healthz` endpoint for monitoring

## Quick Start

### Local Development

1. Install dependencies:
```bash
uv sync
```

2. Run the service:
```bash
uvicorn solcast_proxy.app:app --reload
```

### Docker Compose

1. Start the service:
```bash
docker-compose up -d
```

2. Check health:
```bash
curl http://localhost:8000/healthz
```

## API Endpoints

### GET `/rooftop_sites/{site_id}/forecasts`

Get Solcast forecasts with caching. Mirrors the official Solcast API endpoint structure.

**Path parameters:**
- `site_id`: Your Solcast site ID

**Query parameters:**
- `api_key` (required): Your Solcast API key
- All other query parameters are passed through to Solcast API

**Response headers:**
- `X-Cache`: `hit`, `miss`, or `stale` (proxy-specific)
- `X-Fetched-At`: ISO-8601 timestamp (proxy-specific)

**Example:**
```bash
curl "http://localhost:8000/rooftop_sites/YOUR_SITE_ID/forecasts?api_key=YOUR_API_KEY"
```

### GET `/rooftop_sites/{site_id}/forecasts/history`

Get historical forecast data (proxy-specific endpoint).

**Path parameters:**
- `site_id`: Your Solcast site ID

**Query parameters:**
- `api_key` (required): Your Solcast API key
- `limit` (default: 100, max: 1000): Maximum number of items
- `since` (optional): ISO-8601 datetime (inclusive)
- `until` (optional): ISO-8601 datetime (inclusive)

**Example:**
```bash
curl "http://localhost:8000/rooftop_sites/YOUR_SITE_ID/forecasts/history?api_key=YOUR_API_KEY&limit=50&since=2024-01-01T00:00:00"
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

Environment variables (optional, all have defaults):

- `CACHE_TTL_HOURS` (default: 4): Cache TTL for fresh data
- `MAX_STALE_HOURS` (default: 24): Maximum age to serve stale cache
- `DB_PATH` (default: `/data/cache.db`): SQLite database path
- `HTTP_TIMEOUT_S` (default: 15): HTTP request timeout
- `HTTP_RETRIES` (default: 3): Number of retry attempts
- `HISTORY_RETENTION_DAYS` (default: 30): Days to keep history

**Note**: No API keys or site IDs need to be configured. Clients provide their own API keys via query parameters.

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

