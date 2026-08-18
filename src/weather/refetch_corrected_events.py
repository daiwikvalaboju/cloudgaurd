"""Targeted weather regeneration for date-corrected events.

Four events had their year mis-transcribed from the source catalog. Three of
them already had IFS HRES windows fetched against the *wrong* year, so their
features described weather that has nothing to do with the event.

Run:  python -m src.weather.refetch_corrected_events

Only the affected events are touched; the other 88 event windows and every
negative sample outside these cells are left alone.
"""

from __future__ import annotations

from datetime import timedelta

import pandas as pd

from src.config import EVENTS_DIR, WEATHER_DIR
from src.weather.fetch_ifs import fetch_elevation, fetch_ifs_hourly

# event_id -> (wrong date the data was fetched for, corrected date)
CORRECTED = {
    "CB0074": ("2017-06-16", "2013-06-16"),   # -> pre-2017, leaves the model set
    "CB0100": ("2020-07-19", "2018-07-19"),
    "CB0042": ("2008-09-07", "2019-09-07"),   # -> enters the model set
    "CB0106": ("2020-08-19", "2022-08-19"),
}

DAYS_BEFORE, DAYS_AFTER = 3, 1


def sync_event_locations() -> None:
    """event_locations.csv is merged on `date`, so it must carry the fix too."""
    path = EVENTS_DIR / "event_locations.csv"
    locs = pd.read_csv(path)
    changed = 0
    for eid, (_old, new) in CORRECTED.items():
        row = locs.event_id == eid
        if row.any() and str(locs.loc[row, "date"].iloc[0]) != new:
            locs.loc[row, "date"] = new
            changed += 1
    locs.to_csv(path, index=False)
    print(f"event_locations.csv: {changed} dates synced")


def main() -> None:
    sync_event_locations()

    events = pd.read_csv(EVENTS_DIR / "master_events.csv")
    locs = pd.read_csv(EVENTS_DIR / "event_locations.csv")
    merged = events.merge(locs, on=["event_id", "location", "state", "date"], how="left")

    manifest_path = WEATHER_DIR / "ifs_manifest.csv"
    manifest = pd.read_csv(manifest_path)
    out_dir = WEATHER_DIR / "ifs"

    for eid, (old, new) in CORRECTED.items():
        parquet = out_dir / f"{eid}.parquet"
        year = int(new[:4])

        # Discard anything fetched against the wrong date.
        if parquet.exists():
            parquet.unlink()
            print(f"{eid}: removed stale window fetched for {old}")
        manifest = manifest[manifest.event_id != eid]

        if year < 2017:
            print(f"{eid}: {new} is outside the 2017+ window — no weather needed")
            continue

        ev = merged[merged.event_id == eid]
        if ev.empty or pd.isna(ev["lat"].iloc[0]):
            print(f"{eid}: SKIP — no coordinates in event_locations.csv")
            continue

        lat, lon = float(ev["lat"].iloc[0]), float(ev["lon"].iloc[0])
        dt = pd.Timestamp(new).date()
        start, end = dt - timedelta(days=DAYS_BEFORE), dt + timedelta(days=DAYS_AFTER)
        try:
            elevation = fetch_elevation(lat, lon)
            df = fetch_ifs_hourly(lat, lon, start, end, elevation=elevation)
            df.to_parquet(parquet)
            manifest = pd.concat([manifest, pd.DataFrame([{
                "event_id": eid, "location": ev["location"].iloc[0], "date": new,
                "lat": lat, "lon": lon, "elevation": elevation,
                "start": start.isoformat(), "end": end.isoformat(),
                "hours": len(df), "null_cells": int(df.isna().sum().sum()), "status": "ok",
            }])], ignore_index=True)
            print(f"{eid}: refetched {start}..{end} at {lat:.4f},{lon:.4f} "
                  f"elev={elevation} hours={len(df)}")
        except Exception as e:
            print(f"{eid}: FAILED {type(e).__name__}: {e}")

    manifest.to_csv(manifest_path, index=False)
    print(f"\nmanifest now holds {len(manifest)} event windows")

    # Negatives were sampled inside the wrong year for these cells; drop them so
    # the rebuild reselects against the corrected dates.
    neg_path = WEATHER_DIR / "negative_samples.csv"
    if neg_path.exists():
        neg = pd.read_csv(neg_path)
        before = len(neg)
        neg = neg[~neg.event_id.isin(CORRECTED)]
        neg.to_csv(neg_path, index=False)
        print(f"negative_samples.csv: dropped {before - len(neg)} rows tied to corrected events")

    neg_manifest = WEATHER_DIR / "ifs_neg_manifest.csv"
    if neg_manifest.exists():
        nm = pd.read_csv(neg_manifest)
        before = len(nm)
        nm = nm[~nm.sample_id.astype(str).str.split("_").str[0].isin(CORRECTED)]
        nm.to_csv(neg_manifest, index=False)
        print(f"ifs_neg_manifest.csv: dropped {before - len(nm)} stale negative windows")


if __name__ == "__main__":
    main()
