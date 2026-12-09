"""Tests for Google Maps geocoding and Open-Meteo weather integrations.

External HTTP calls are mocked so the suite is fast, deterministic, and works offline.
"""
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.api.v1.endpoints import concerts
from app.services.integrations.google_maps import build_google_maps_url, get_venue_coordinates
from app.services.integrations.weather import get_concert_weather, get_weather_for_venue


def _mock_async_client(response=None, side_effect=None):
    """Build a mock httpx.AsyncClient context manager."""
    client = AsyncMock()
    if side_effect is not None:
        client.get.side_effect = side_effect
    else:
        client.get.return_value = response

    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=client)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


def _mock_http_response(payload):
    resp = MagicMock()
    resp.raise_for_status.return_value = None
    resp.json.return_value = payload
    return resp


# ---------------------------------------------------------------- Google Maps

def test_build_google_maps_url_encodes_query():
    url = build_google_maps_url("The Chapel, San Francisco, CA")
    assert url == "https://www.google.com/maps/search/?api=1&query=The+Chapel%2C+San+Francisco%2C+CA"


def test_get_venue_coordinates_returns_location():
    payload = [{
        "display_name": "The Chapel, San Francisco, CA, USA",
        "lat": "37.7604",
        "lon": "-122.4214",
    }]
    mock_cm = _mock_async_client(response=_mock_http_response(payload))

    with patch("app.services.integrations.google_maps.httpx.AsyncClient", return_value=mock_cm):
        result = asyncio.run(get_venue_coordinates("The Chapel, San Francisco, CA"))

    assert result["address"] == "The Chapel, San Francisco, CA, USA"
    assert result["latitude"] == pytest.approx(37.7604)
    assert result["longitude"] == pytest.approx(-122.4214)
    assert result["google_maps_url"].startswith("https://www.google.com/maps/search/?api=1&query=")


@pytest.mark.parametrize("bad_address", ["", "   "])
def test_get_venue_coordinates_rejects_empty_address(bad_address):
    with pytest.raises(HTTPException) as exc:
        asyncio.run(get_venue_coordinates(bad_address))
    assert exc.value.status_code == 400


def test_get_venue_coordinates_returns_404_when_no_matches():
    mock_cm = _mock_async_client(response=_mock_http_response([]))

    with patch("app.services.integrations.google_maps.httpx.AsyncClient", return_value=mock_cm):
        with pytest.raises(HTTPException) as exc:
            asyncio.run(get_venue_coordinates("Nonexistent Venue Nowhere"))
    assert exc.value.status_code == 404


def test_get_venue_coordinates_returns_503_on_http_error():
    mock_cm = _mock_async_client(side_effect=httpx.ConnectError("connection failed"))

    with patch("app.services.integrations.google_maps.httpx.AsyncClient", return_value=mock_cm):
        with pytest.raises(HTTPException) as exc:
            asyncio.run(get_venue_coordinates("The Chapel"))
    assert exc.value.status_code == 503


# ---------------------------------------------------------------- Weather

def test_get_concert_weather_maps_temperature_and_condition():
    payload = {
        "current_weather": {
            "temperature": 20.0,
            "windspeed": 12.5,
            "weathercode": 2,
        }
    }
    mock_cm = _mock_async_client(response=_mock_http_response(payload))

    with patch("app.services.integrations.weather.httpx.AsyncClient", return_value=mock_cm):
        result = asyncio.run(get_concert_weather(37.7604, -122.4214))

    assert result == {
        "temperature_celsius": 20.0,
        "temperature_fahrenheit": 68.0,
        "windspeed_kmh": 12.5,
        "weathercode": 2,
        "condition": "Partly cloudy",
    }


def test_get_concert_weather_handles_unknown_wmo_code():
    payload = {"current_weather": {"temperature": 0.0, "windspeed": 5.0, "weathercode": 999}}
    mock_cm = _mock_async_client(response=_mock_http_response(payload))

    with patch("app.services.integrations.weather.httpx.AsyncClient", return_value=mock_cm):
        result = asyncio.run(get_concert_weather(42.96, -85.66))

    assert result["temperature_fahrenheit"] == 32.0
    assert result["condition"] == "Unknown"


def test_get_concert_weather_returns_502_when_missing_current_weather():
    mock_cm = _mock_async_client(response=_mock_http_response({}))

    with patch("app.services.integrations.weather.httpx.AsyncClient", return_value=mock_cm):
        with pytest.raises(HTTPException) as exc:
            asyncio.run(get_concert_weather(42.96, -85.66))
    assert exc.value.status_code == 502


def test_get_concert_weather_returns_503_on_http_error():
    mock_cm = _mock_async_client(side_effect=httpx.TimeoutException("timed out"))

    with patch("app.services.integrations.weather.httpx.AsyncClient", return_value=mock_cm):
        with pytest.raises(HTTPException) as exc:
            asyncio.run(get_concert_weather(42.96, -85.66))
    assert exc.value.status_code == 503


def test_get_weather_for_venue_combines_location_and_weather():
    fake_location = {
        "address": "Van Andel Arena, Grand Rapids, MI",
        "latitude": 42.9625,
        "longitude": -85.6714,
        "google_maps_url": "https://www.google.com/maps/search/?api=1&query=Van+Andel+Arena",
    }
    fake_weather = {
        "temperature_celsius": 15.0,
        "temperature_fahrenheit": 59.0,
        "windspeed_kmh": 8.0,
        "weathercode": 0,
        "condition": "Clear sky",
    }

    with patch("app.services.integrations.weather.get_venue_coordinates", new=AsyncMock(return_value=fake_location)), \
         patch("app.services.integrations.weather.get_concert_weather", new=AsyncMock(return_value=fake_weather)):
        result = asyncio.run(get_weather_for_venue("Van Andel Arena, Grand Rapids, MI"))

    assert result == {"location": fake_location, "weather": fake_weather}


# ---------------------------------------------------------------- Endpoint

def test_location_weather_endpoint_returns_combined_data(make_app, make_concert):
    concert = make_concert(venue="The Intersection", city="Grand Rapids", state="MI")
    fake_response = {
        "location": {
            "address": "The Intersection, Grand Rapids, MI",
            "latitude": 42.96,
            "longitude": -85.67,
            "google_maps_url": "https://www.google.com/maps/search/?api=1&query=The+Intersection",
        },
        "weather": {
            "temperature_celsius": 10.0,
            "temperature_fahrenheit": 50.0,
            "windspeed_kmh": 14.0,
            "weathercode": 1,
            "condition": "Mainly clear",
        },
    }

    client = TestClient(make_app(concerts.router))
    with patch("app.api.v1.endpoints.concerts.get_weather_for_venue", new=AsyncMock(return_value=fake_response)) as mock_fn:
        res = client.get(f"/api/v1/concerts/{concert.id}/location-weather")

    assert res.status_code == 200
    assert res.json() == fake_response
    mock_fn.assert_awaited_once_with("The Intersection, Grand Rapids, MI")
