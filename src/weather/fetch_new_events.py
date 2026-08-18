#!/usr/bin/env python3
"""Fetch IFS HRES weather data for newly added India events.

Reads from cloudburst_events_verified_india.csv and fetches weather data
for any events missing from the ifs manifest.
"""

from __future__ import annotations

import csv
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

from src.config import (
    CORE_VARIABLES,
    ELEVATION_URL,
    HISTORICAL_FORECAST_URL,
    IFS_MODEL,
    USER_AGENT,
    WEATHER_DIR,
)

PROJECT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT / "data"

RATE_LIMIT_S = 0.5


def fetch_elevation(lat: float, lon: float) -> float | None:
    try:
        r = requests.get(ELEVATION_URL, params={"latitude": lat, "longitude": lon},
                         headers={"User-Agent": USER_AGENT}, timeout=30)
        r.raise_for_status()
        vals = r.json().get("elevation", [])
        return vals[0] if vals else None
    except Exception:
        return None


def fetch_ifs_hourly(lat: float, lon: float, start: date, end: date,
                     elevation: float | None = None) -> pd.DataFrame:
    params = {
        "latitude": lat, "longitude": lon,
        "start_date": start.isoformat(), "end_date": end.isoformat(),
        "timezone": "Asia/Kolkata", "models": IFS_MODEL,
        "hourly": ",".join(CORE_VARIABLES),
    }
    if elevation is not None:
        params["elevation"] = elevation
    r = requests.get(HISTORICAL_FORECAST_URL, params=params,
                     headers={"User-Agent": USER_AGENT}, timeout=60)
    r.raise_for_status()
    data = r.json()
    hourly = data.get("hourly")
    if not hourly or not hourly.get("time"):
        raise ValueError(f"No data for {start}..{end} at ({lat},{lon})")
    df = pd.DataFrame(hourly)
    df["time"] = pd.to_datetime(df["time"], utc=True).dt.tz_convert("Asia/Kolkata")
    df = df.set_index("time")
    df.index.name = "ist_time"
    return df


def main():
    verified_path = DATA_DIR / "cloudburst_events_verified_india.csv"
    manifest_path = WEATHER_DIR / "ifs_manifest.csv"
    out_dir = WEATHER_DIR / "ifs"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Load existing manifest
    existing_ids = set()
    if manifest_path.exists():
        existing_m = pd.read_csv(manifest_path)
        existing_ids = set(existing_m["event_id"])

    # Load verified events from 2017+
    events = []
    with open(verified_path, newline="") as f:
        for r in csv.DictReader(f):
            try:
                yr = int(r["date"][:4])
            except (ValueError, IndexError):
                continue
            if yr < 2017:
                continue
            if r["event_id"] in existing_ids:
                print(f"skip {r['event_id']} (already in manifest)")
                continue
            if not r.get("latitude", "").strip() or not r.get("longitude", "").strip():
                print(f"skip {r['event_id']} (no coordinates)")
                continue
            events.append(r)

    print(f"\n{len(events)} new events to fetch\n")

    manifest_rows = []
    for ev in events:
        ev_id = ev["event_id"]
        lat, lon = float(ev["latitude"]), float(ev["longitude"])
        ev_date = pd.to_datetime(ev["date"]).date()
        start = ev_date - timedelta(days=3)
        end = ev_date + timedelta(days=1)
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
                "event_id": ev_id, "location": ev.get("place", ""),
                "date": ev["date"], "lat": lat, "lon": lon,
                "elevation": elevation,
                "start": start.isoformat(), "end": end.isoformat(),
                "hours": len(df), "null_cells": n_none, "status": "ok",
            })
            print(f"ok   {ev_id} {ev['date']} {ev.get('place','')[:40]:<42} "
                  f"elev={elevation} hours={len(df)} nulls={n_none}")
        except Exception as e:
            manifest_rows.append({
                "event_id": ev_id, "location": ev.get("place", ""),
                "date": ev["date"], "lat": lat, "lon": lon,
                "elevation": None,
                "start": start.isoformat(), "end": end.isoformat(),
                "hours": 0, "null_cells": 0, "status": f"error: {type(e).__name__}: {e}",
            })
            print(f"FAIL {ev_id} {ev['date']} {ev.get('place','')[:40]:<42} "
                  f"{type(e).__name__}: {e}")
        time.sleep(RATE_LIMIT_S)

    if manifest_rows:
        new_m = pd.DataFrame(manifest_rows)
        if manifest_path.exists():
            old_m = pd.read_csv(manifest_path)
            combined = pd.concat([old_m, new_m], ignore_index=True)
            combined = combined.drop_duplicates("event_id", keep="last")
        else:
            combined = new_m
        combined.to_csv(manifest_path, index=False)
        ok_count = sum(1 for r in manifest_rows if r["status"] == "ok")
        fail_count = sum(1 for r in manifest_rows if r["status"] != "ok")
        print(f"\n--- Done: {ok_count} ok, {fail_count} failed ---")
    else:
        print("\n--- No new events to fetch ---")


if __name__ == "__main__":
    main()
