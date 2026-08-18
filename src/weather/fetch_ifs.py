from __future__ import annotations

import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import requests

from src.config import (
    ARCHIVE_URL,
    CORE_VARIABLES,
    ELEVATION_URL,
    EVENTS_DIR,
    FORECAST_URL,
    HISTORICAL_FORECAST_URL,
    IFS_MODEL,
    USER_AGENT,
    WEATHER_DIR,
)


def fetch_elevation(lat: float, lon: float) -> float | None:
    """True terrain elevation (m, 90m DEM) for a coordinate, via Open-Meteo."""
    r = requests.get(ELEVATION_URL, params={"latitude": lat, "longitude": lon},
                     headers={"User-Agent": USER_AGENT}, timeout=30)
    r.raise_for_status()
    vals = r.json().get("elevation", [])
    return vals[0] if vals else None


def _get_json(url: str, params: dict) -> dict:
    r = requests.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=60)
    r.raise_for_status()
    return r.json()


def fetch_ifs_hourly(lat: float, lon: float, start: date, end: date,
                     elevation: float | None = None,
                     url: str = HISTORICAL_FORECAST_URL) -> pd.DataFrame:
    """Fetch hourly IFS HRES core variables for [start, end] inclusive (IST).

    Uses the archived historical-forecast API for training data and the live
    forecast API for production inference, keeping the SAME model (ecmwf_ifs)
    and the SAME variable set so training and inference features match exactly.
    """
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "timezone": "Asia/Kolkata",
        "models": IFS_MODEL,
        "hourly": ",".join(CORE_VARIABLES),
    }
    if elevation is not None:
        params["elevation"] = elevation
    data = _get_json(url, params)
    hourly = data.get("hourly")
    if not hourly or not hourly.get("time"):
        raise ValueError(f"No data returned for {start}..{end} at ({lat},{lon})")
    df = pd.DataFrame(hourly)
    df["time"] = pd.to_datetime(df["time"], utc=True).dt.tz_convert("Asia/Kolkata")
    df = df.set_index("time")
    df.index.name = "ist_time"
    df.attrs["model"] = IFS_MODEL
    df.attrs["elevation"] = elevation
    df.attrs["lat"] = lat
    df.attrs["lon"] = lon
    return df


def fetch_ifs_forecast(lat: float, lon: float, days: int = 3,
                       elevation: float | None = None) -> pd.DataFrame:
    """Production inference path: live IFS HRES forecast, same variables."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "forecast_days": days,
        "timezone": "Asia/Kolkata",
        "models": IFS_MODEL,
        "hourly": ",".join(CORE_VARIABLES),
    }
    if elevation is not None:
        params["elevation"] = elevation
    data = _get_json(FORECAST_URL, params)
    hourly = data.get("hourly")
    if not hourly or not hourly.get("time"):
        raise ValueError(f"No forecast returned for ({lat},{lon})")
    df = pd.DataFrame(hourly)
    df["time"] = pd.to_datetime(df["time"], utc=True).dt.tz_convert("Asia/Kolkata")
    df = df.set_index("time")
    df.index.name = "ist_time"
    return df


def fetch_event_windows(days_before: int = 3, days_after: int = 1,
                        rate_limit_s: float = 0.4) -> pd.DataFrame:
    """Fetch IFS HRES hourly weather for each 2017+ event location.

    Window = [event_date - days_before, event_date + days_after] (IST).
    Saves one Parquet per event under data/weather/ifs/ and returns a manifest.
    """
    events = pd.read_csv(EVENTS_DIR / "master_events.csv")
    locs = pd.read_csv(EVENTS_DIR / "event_locations.csv")
    merged = events.merge(locs, on=["event_id", "location", "state", "date"], how="left")
    merged["dt"] = pd.to_datetime(merged["date"])
    merged = merged[merged["dt"].dt.year >= 2017]
    merged = merged[merged["coord_source"].notna()]
    merged = merged[(merged["lat"].notna()) & (merged["lon"].notna())]

    out_dir = WEATHER_DIR / "ifs"
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = WEATHER_DIR / "ifs_manifest.csv"
    manifest_rows = []

    for _, ev in merged.iterrows():
        ev_id, lat, lon = ev["event_id"], float(ev["lat"]), float(ev["lon"])
        start = ev["dt"].date() - timedelta(days=days_before)
        end = ev["dt"].date() + timedelta(days=days_after)
        out_file = out_dir / f"{ev_id}.parquet"
        if out_file.exists():
            print(f"skip {ev_id} (cached)")
            continue
        try:
            elevation = fetch_elevation(lat, lon)
            df = fetch_ifs_hourly(lat, lon, start, end, elevation=elevation)
            n_none = int(df.isna().sum().sum())
            df.to_parquet(out_file)
            manifest_rows.append({
                "event_id": ev_id, "location": ev["location"], "date": ev["date"],
                "lat": lat, "lon": lon, "elevation": elevation,
                "start": start.isoformat(), "end": end.isoformat(),
                "hours": len(df), "null_cells": n_none, "status": "ok",
            })
            print(f"ok   {ev_id} {ev['date']} {ev['location'][:40]:<42} elev={elevation} "
                  f"hours={len(df)} nulls={n_none}")
        except Exception as e:
            manifest_rows.append({
                "event_id": ev_id, "location": ev["location"], "date": ev["date"],
                "lat": lat, "lon": lon, "elevation": None,
                "start": start.isoformat(), "end": end.isoformat(),
                "hours": 0, "null_cells": 0, "status": f"error: {type(e).__name__}: {e}",
            })
            print(f"FAIL {ev_id} {ev['date']} {ev['location'][:40]:<42} {type(e).__name__}: {e}")
        time.sleep(rate_limit_s)

    manifest = pd.DataFrame(manifest_rows)
    if manifest_path.exists():
        manifest = pd.concat([pd.read_csv(manifest_path), manifest], ignore_index=True)
        manifest = manifest.drop_duplicates("event_id", keep="last")
    manifest.to_csv(manifest_path, index=False)
    return manifest


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "forecast-test":
        df = fetch_ifs_forecast(30.58, 79.08, days=2, elevation=1982)
        print(df.tail(3))
    else:
        m = fetch_event_windows()
        print("\n--- manifest summary ---")
        print(m["status"].str.split(":").str[0].value_counts().to_string())
        print(f"\nwrote {len(m)} rows -> {WEATHER_DIR / 'ifs_manifest.csv'}")
