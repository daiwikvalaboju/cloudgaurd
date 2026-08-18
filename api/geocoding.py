"""Geocoding and reverse geocoding via OpenStreetMap Nominatim.

Provides forward search (text → coordinates) and reverse lookup
(coordinates → place/district/state) with in-memory caching and
rate limiting (~1 req/s per Nominatim usage policy).
"""
from __future__ import annotations

import time
import threading
from typing import Any

import requests

from src.config import USER_AGENT

_NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
_REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"

# India bounding box (approx)
INDIA_BOUNDS = {
    "lat_min": 6.5, "lat_max": 37.5,
    "lon_min": 68.0, "lon_max": 98.0,
}

_cache: dict[str, Any] = {}
_lock = threading.Lock()
_last_req_time: float = 0.0
_MIN_INTERVAL = 1.0  # Nominatim: max 1 req/s


def _rate_limit() -> None:
    global _last_req_time
    with _lock:
        elapsed = time.time() - _last_req_time
        if elapsed < _MIN_INTERVAL:
            time.sleep(_MIN_INTERVAL - elapsed)
        _last_req_time = time.time()


def _nominatim_get(params: dict) -> dict | list | None:
    params.setdefault("format", "json")
    params.setdefault("addressdetails", "1")
    params.setdefault("limit", "1")
    headers = {"User-Agent": USER_AGENT}
    _rate_limit()
    try:
        r = requests.get(_NOMINATIM_URL if "lat" not in params else _REVERSE_URL,
                         params=params, headers=headers, timeout=15)
        r.raise_for_status()
        return r.json()
    except Exception:
        return None


def is_in_india(lat: float, lon: float) -> bool:
    """Quick bounding-box check for India coordinates."""
    return (INDIA_BOUNDS["lat_min"] <= lat <= INDIA_BOUNDS["lat_max"] and
            INDIA_BOUNDS["lon_min"] <= lon <= INDIA_BOUNDS["lon_max"])


def reverse_geocode(lat: float, lon: float) -> dict:
    """Coordinates → place/district/state/country.

    Returns a dict with keys: place, district, state, country, lat, lon.
    Gracefully handles missing fields.
    """
    cache_key = f"rev:{round(lat, 4)},{round(lon, 4)}"
    with _lock:
        if cache_key in _cache:
            return _cache[cache_key]

    result = _nominatim_get({
        "url": _REVERSE_URL,
        "lat": lat, "lon": lon,
        "zoom": "10",
    })
    if not result or not isinstance(result, dict):
        return {"place": None, "district": None, "state": None,
                "country": "India", "lat": lat, "lon": lon}

    addr = result.get("address", {})
    # Nominatim hierarchy: city/town/village → county/district → state → country
    place = (addr.get("city") or addr.get("town") or addr.get("village") or
             addr.get("hamlet") or addr.get("suburb") or addr.get("neighbourhood") or
             result.get("display_name", "").split(",")[0])
    district = (addr.get("county") or addr.get("district") or addr.get("state_district") or None)
    state = addr.get("state", None)
    country = addr.get("country", "India")

    out = {
        "place": place,
        "district": district,
        "state": state,
        "country": country,
        "lat": lat,
        "lon": lon,
    }
    with _lock:
        _cache[cache_key] = out
    return out


def search_places(query: str, limit: int = 5) -> list[dict]:
    """Forward geocode: text query → list of {place, district, state, country, lat, lon}.

    Restricts results to India via bounded viewbox.
    """
    cache_key = f"fwd:{query.lower().strip()}:{limit}"
    with _lock:
        if cache_key in _cache:
            return _cache[cache_key]

    params = {
        "q": query,
        "format": "json",
        "addressdetails": "1",
        "limit": str(min(limit, 10)),
        "countrycodes": "in",
        "viewbox": f"{INDIA_BOUNDS['lon_min']},{INDIA_BOUNDS['lat_max']},{INDIA_BOUNDS['lon_max']},{INDIA_BOUNDS['lat_min']}",
        "bounded": "1",
    }
    headers = {"User-Agent": USER_AGENT}
    _rate_limit()
    try:
        r = requests.get(_NOMINATIM_URL, params=params, headers=headers, timeout=15)
        r.raise_for_status()
        results = r.json()
    except Exception:
        results = []

    out = []
    for item in results:
        addr = item.get("address", {})
        place = (addr.get("city") or addr.get("town") or addr.get("village") or
                 addr.get("hamlet") or addr.get("suburb") or item.get("display_name", "").split(",")[0])
        district = addr.get("county") or addr.get("district") or addr.get("state_district") or None
        state = addr.get("state", None)
        country = addr.get("country", "India")
        try:
            lat = float(item["lat"])
            lon = float(item["lon"])
        except (KeyError, ValueError):
            continue
        out.append({
            "place": place,
            "district": district,
            "state": state,
            "country": country,
            "lat": lat,
            "lon": lon,
        })

    with _lock:
        _cache[cache_key] = out
    return out
