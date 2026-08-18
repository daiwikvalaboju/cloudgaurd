from __future__ import annotations

import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import EVENTS_DIR, WEATHER_DIR
from src.weather.fetch_ifs import fetch_elevation, fetch_ifs_hourly


def _cell_key(lat: float, lon: float) -> str:
    """Stable ~100m-resolution cell key (decimal string, avoids float ties)."""
    return f"{lat:.4f}|{lon:.4f}"


def select_negative_days(negatives_per_positive: int = 10, seed: int = 42) -> pd.DataFrame:
    """Choose negative sample days: same cell, same year, monsoon months.

    Exclusions (anti-contamination):
      - any day within +/-3 days of the anchor event itself;
      - any day within +/-3 days of another known event within ~1km of the cell;
      - days in June-September only (cloudburst season).
    No weather-based filtering, to avoid biasing negatives toward dry days.
    """
    rng = np.random.default_rng(seed)
    manifest = pd.read_csv(WEATHER_DIR / "ifs_manifest.csv")
    ok = manifest[manifest["status"] == "ok"]

    events = pd.read_csv(EVENTS_DIR / "master_events.csv")
    events["dt"] = pd.to_datetime(events["date"])
    events["dt_end"] = pd.to_datetime(events["date_end"], errors="coerce").fillna(events["dt"])
    locs = pd.read_csv(EVENTS_DIR / "event_locations.csv")
    ev_loc = events.merge(locs, on=["event_id", "location", "state", "date"], how="left")

    selected: list[dict] = []
    used: set[tuple] = set()
    for _, row in ok.iterrows():
        ev_id = row["event_id"]
        ev = ev_loc[ev_loc["event_id"] == ev_id]
        if ev.empty or pd.isna(ev["lat"].iloc[0]):
            continue
        lat, lon = float(ev["lat"].iloc[0]), float(ev["lon"].iloc[0])
        cell = _cell_key(lat, lon)
        event_day = pd.Timestamp(ev["dt"].iloc[0])
        year = event_day.year

        # Anchor event exclusion (always): [event-3d, event_end+3d].
        d0 = pd.Timestamp(ev["dt"].iloc[0]) - pd.Timedelta(days=3)
        d1 = pd.Timestamp(ev["dt_end"].iloc[0]) + pd.Timedelta(days=3)
        excluded = set(pd.date_range(d0, d1, freq="D"))

        # Nearby events (same cell key): exclude around them too.
        clat, clon = cell.split("|")
        nearby = ev_loc[
            ev_loc["lat"].notna() & ev_loc["lon"].notna()
            & (ev_loc["lat"].map(lambda x: f"{x:.4f}") == clat)
            & (ev_loc["lon"].map(lambda x: f"{x:.4f}") == clon)
        ]
        for _, e in nearby.iterrows():
            if e["event_id"] == ev_id:
                continue
            ed0 = pd.Timestamp(e["dt"]) - pd.Timedelta(days=3)
            ed1 = pd.Timestamp(e["dt_end"]) + pd.Timedelta(days=3)
            excluded.update(pd.date_range(ed0, ed1, freq="D"))

        start = pd.Timestamp(year, 6, 1)
        end = pd.Timestamp(year, 9, 30)
        candidates = [d for d in pd.date_range(start, end, freq="D")
                      if d not in excluded and (cell, d.date()) not in used]
        rng.shuffle(candidates)

        n = 0
        for d in candidates:
            if n >= negatives_per_positive:
                break
            selected.append({"event_id": ev_id, "date": d.date().isoformat(),
                             "year": year, "month": d.month,
                             "lat": lat, "lon": lon, "location": ev["location"].iloc[0]})
            used.add((cell, d.date()))
            n += 1

    out = pd.DataFrame(selected)
    out.to_csv(WEATHER_DIR / "negative_samples.csv", index=False)
    print(f"selected {len(out)} negative days across "
          f"{out['event_id'].nunique() if not out.empty else 0} cells")
    return out


def fetch_negative_windows(rate_limit_s: float = 0.35) -> pd.DataFrame:
    """Fetch IFS HRES windows [D-3, D-1] for every selected negative day."""
    sel = pd.read_csv(WEATHER_DIR / "negative_samples.csv")
    out_dir = WEATHER_DIR / "ifs_neg"
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = WEATHER_DIR / "ifs_neg_manifest.csv"
    if manifest_path.exists():
        done = set(pd.read_csv(manifest_path)["sample_id"])
    else:
        done = set()

    rows = []
    for _, r in sel.iterrows():
        sample_id = f"{r['event_id']}_{r['date']}"
        if sample_id in done:
            continue
        dt = pd.Timestamp(r["date"]).date()
        start = dt - timedelta(days=3)
        end = dt - timedelta(days=1)
        try:
            elev = fetch_elevation(float(r["lat"]), float(r["lon"]))
            df = fetch_ifs_hourly(float(r["lat"]), float(r["lon"]), start, end, elevation=elev)
            df.to_parquet(out_dir / f"{sample_id}.parquet")
            rows.append({"sample_id": sample_id, "event_id": r["event_id"], "date": r["date"],
                         "lat": r["lat"], "lon": r["lon"], "hours": len(df),
                         "null_cells": int(df.isna().sum().sum()), "status": "ok"})
        except Exception as e:
            rows.append({"sample_id": sample_id, "event_id": r["event_id"], "date": r["date"],
                         "lat": r["lat"], "lon": r["lon"], "hours": 0, "null_cells": 0,
                         "status": f"error: {type(e).__name__}: {e}"})
        time.sleep(rate_limit_s)
        if len(rows) % 25 == 0:
            m = pd.read_csv(manifest_path) if manifest_path.exists() else pd.DataFrame()
            pd.concat([m, pd.DataFrame(rows)], ignore_index=True).drop_duplicates("sample_id").to_csv(manifest_path, index=False)
            print(f"progress: {len(rows)} fetched", flush=True)

    m = pd.read_csv(manifest_path) if manifest_path.exists() else pd.DataFrame()
    m = pd.concat([m, pd.DataFrame(rows)], ignore_index=True).drop_duplicates("sample_id")
    m.to_csv(manifest_path, index=False)
    print(f"\nnegative windows: {len(m)} total, status summary:")
    print(m["status"].str.split(":").str[0].value_counts().to_string())
    return m


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "select":
        select_negative_days()
    elif len(sys.argv) > 1 and sys.argv[1] == "fetch":
        fetch_negative_windows()
    else:
        print("usage: python -m src.weather.fetch_negatives select|fetch")
