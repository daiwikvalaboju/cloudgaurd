from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import requests

from src.config import CORE_VARIABLES, ELEVATION_URL, FORECAST_URL, IFS_MODEL, USER_AGENT

_ELEV_CACHE: dict[tuple[float, float], float | None] = {}
_IST_TZ = ZoneInfo("Asia/Kolkata")


class WeatherUnavailableError(RuntimeError):
    """Raised when the live weather service cannot produce usable data."""


def get_elevation(lat: float, lon: float) -> float | None:
    key = (round(lat, 4), round(lon, 4))
    if key in _ELEV_CACHE:
        return _ELEV_CACHE[key]
    try:
        r = requests.get(ELEVATION_URL, params={"latitude": lat, "longitude": lon},
                         headers={"User-Agent": USER_AGENT}, timeout=20)
        r.raise_for_status()
        val = r.json().get("elevation", [None])[0]
    except Exception:
        val = None
    _ELEV_CACHE[key] = val
    return val


def fetch_hourly(lat: float, lon: float, elevation: float | None,
                 past_days: int, forecast_days: int) -> pd.DataFrame:
    """Live IFS HRES hourly core variables (IST), past+forecast.

    Uses the SAME model (ecmwf_ifs) and the SAME 13 variables as training so the
    feature construction in inference matches training exactly.
    """
    params = {
        "latitude": lat, "longitude": lon,
        "past_days": past_days, "forecast_days": forecast_days,
        "timezone": "Asia/Kolkata", "models": IFS_MODEL,
        "hourly": ",".join(CORE_VARIABLES),
    }
    if elevation is not None:
        params["elevation"] = elevation
    try:
        r = requests.get(FORECAST_URL, params=params,
                         headers={"User-Agent": USER_AGENT}, timeout=60)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        raise WeatherUnavailableError(f"weather service error: {type(e).__name__}") from e
    hourly = data.get("hourly")
    if not hourly or not hourly.get("time"):
        raise WeatherUnavailableError("weather service returned no hourly data")
    df = pd.DataFrame(hourly)
    df["time"] = pd.to_datetime(df["time"], utc=True).dt.tz_convert("Asia/Kolkata")
    df = df.set_index("time")
    df.index.name = "ist_time"
    return df[~df.index.duplicated(keep="last")]


def target_windows(df: pd.DataFrame, target_days: int, today: datetime.date) -> list[dict]:
    """Build per-target-day 72 h windows starting at (D-3) 05:30 IST.

    Mirrors training exactly: the training window is the 72 hourly IFS values
    starting at (D-3) 05:30 IST and ending at (D) 04:30 IST (verified against the
    training parquet). A target day is included only if its full window is present.
    """
    idx = df.index
    windows = []
    for i in range(target_days):
        d = today + timedelta(days=i)
        start = datetime.combine(d - timedelta(days=3), datetime.min.time(), tzinfo=_IST_TZ)
        start = start.replace(hour=5, minute=30)
        try:
            pos = idx.get_loc(start)
        except KeyError:
            continue  # window start not present -> cannot reproduce training window
        win = df.iloc[pos:pos + 72]
        if len(win) < 72:
            continue
        windows.append({"date": d.isoformat(), "window": win})
    return windows
