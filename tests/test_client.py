"""Unit tests for Solcast API client with mocked responses."""

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from solcast_proxy.client import fetch_solcast_data


@pytest.fixture
def mock_response():
    """Load mock Solcast API response from fixture file."""
    fixtures_dir = Path(__file__).parent / "fixtures"
    fixture_file = fixtures_dir / "solcast_response.json"
    with open(fixture_file) as f:
        return json.load(f)


@pytest.mark.asyncio
async def test_fetch_solcast_data_success(mock_response):
    """Test successful API fetch with mocked response."""
    with patch("solcast_proxy.client.httpx.AsyncClient") as mock_client_class:
        # Use a plain object so response.json() is sync like httpx
        class _Resp:
            status_code = 200
            def json(self):
                return mock_response
        mock_response_obj = _Resp()

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_response_obj)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client_class.return_value = mock_client
        
        result = await fetch_solcast_data()
        
        assert result is not None
        assert "forecasts" in result
        assert len(result["forecasts"]) > 0
        first = result["forecasts"][0]
        assert "period_end" in first
        assert "pv_estimate" in first


@pytest.mark.asyncio
async def test_fetch_solcast_data_with_query_params(mock_response):
    """Test API fetch with additional query parameters."""
    with patch("solcast_proxy.client.httpx.AsyncClient") as mock_client_class:
        class _Resp:
            status_code = 200
            def json(self):
                return mock_response
        mock_response_obj = _Resp()

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_response_obj)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client_class.return_value = mock_client
        
        query_params = {"hours": "24"}
        result = await fetch_solcast_data(query_params)
        
        assert result is not None
        assert "forecasts" in result
        # Verify the URL was called with correct params
        call_args = mock_client.get.call_args
        assert call_args is not None
        assert "hours=24" in call_args[0][0] or "hours" in str(call_args)


@pytest.mark.asyncio
async def test_fetch_solcast_data_failure():
    """Test API fetch failure handling."""
    with patch("solcast_proxy.client.httpx.AsyncClient") as mock_client_class:
        mock_response_obj = AsyncMock()
        mock_response_obj.status_code = 500
        
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_response_obj)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client_class.return_value = mock_client
        
        result = await fetch_solcast_data()
        
        assert result is None


@pytest.mark.asyncio
async def test_fetch_solcast_data_timeout():
    """Test API fetch timeout handling."""
    with patch("solcast_proxy.client.httpx.AsyncClient") as mock_client_class:
        import httpx
        
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=httpx.TimeoutException("Request timeout"))
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client_class.return_value = mock_client
        
        result = await fetch_solcast_data()
        
        assert result is None

