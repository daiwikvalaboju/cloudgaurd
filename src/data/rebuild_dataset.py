#!/usr/bin/env python3
"""Build training dataset from the expanded India cloudburst events.

1. Merges old master_events.csv with new verified India events
2. Selects negative samples for new events
3. Fetches negative sample windows
4. Rebuilds dataset_raw.csv and dataset_splits.csv
"""

from __future__ import annotations

import csv
import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import EVENTS_DIR, WEATHER_DIR, PROCESSED_DIR
from src.weather.fetch_ifs import fetch_elevation, fetch_ifs_hourly

PROJECT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT / "data"


def _cell_key(lat: float, lon: float) -> str:
    return f"{lat:.4f}|{lon:.4f}"


def merge_events():
    """Merge master_events.csv + event_locations.csv with new verified events."""
    old_events = pd.read_csv(EVENTS_DIR / "master_events.csv")
    old_locs = pd.read_csv(EVENTS_DIR / "event_locations.csv")

    verified_path = DATA_DIR / "cloudburst_events_verified_india.csv"
    new_events = pd.read_csv(verified_path)

    # Filter new events to 2017+ only (training-eligible)
    new_events["dt"] = pd.to_datetime(new_events["date"])
    new_events = new_events[new_events["dt"].dt.year >= 2017]

    # Build rows matching master_events.csv schema
    new_master_rows = []
    new_loc_rows = []
    existing_ids = set(old_events["event_id"])

    for _, row in new_events.iterrows():
        eid = row["event_id"]
        if eid in existing_ids:
            continue
        if not row.get("latitude") or pd.isna(row.get("latitude")):
            continue

        new_master_rows.append({
            "event_id": eid,
            "date": row["date"],
            "date_end": "",
            "date_precision": "day",
            "location": row.get("place", ""),
            "state": row.get("state", ""),
            "deaths": "",
            "reference": row.get("source", ""),
            "source_papers": "",
            "match_info": "authoritative_source",
        })

        new_loc_rows.append({
            "event_id": eid,
            "location": row.get("place", ""),
            "state": row.get("state", ""),
            "date": row["date"],
            "lat": float(row["latitude"]),
            "lon": float(row["longitude"]),
            "coord_source": "authoritative",
        })

    if new_master_rows:
        combined_events = pd.concat([old_events, pd.DataFrame(new_master_rows)], ignore_index=True)
        combined_locs = pd.concat([old_locs, pd.DataFrame(new_loc_rows)], ignore_index=True)

        # Save backup and overwrite
        combined_events.to_csv(EVENTS_DIR / "master_events_combined.csv", index=False)
        combined_locs.to_csv(EVENTS_DIR / "event_locations_combined.csv", index=False)

        print(f"Combined events: {len(combined_events)} (old={len(old_events)}, new={len(new_master_rows)})")
        print(f"Combined locations: {len(combined_locs)}")
        return combined_events, combined_locs
    else:
        print("No new events to add")
        return old_events, old_locs


def select_negative_days(events_df, locs_df, negatives_per_positive=10, seed=42):
    """Select negative sample days using combined events."""
    rng = np.random.default_rng(seed)
    manifest = pd.read_csv(WEATHER_DIR / "ifs_manifest.csv")
    ok = manifest[manifest["status"] == "ok"]

    events_df = events_df.copy()
    events_df["dt"] = pd.to_datetime(events_df["date"])
    events_df["dt_end"] = pd.to_datetime(events_df.get("date_end", ""), errors="coerce").fillna(events_df["dt"])

    ev_loc = events_df.merge(locs_df, on=["event_id", "location", "state", "date"], how="left")
    ev_loc = ev_loc[ev_loc["lat"].notna() & ev_loc["lon"].notna()]

    selected = []
    used = set()

    for _, row in ok.iterrows():
        ev_id = row["event_id"]
        ev = ev_loc[ev_loc["event_id"] == ev_id]
        if ev.empty:
            continue
        lat, lon = float(ev["lat"].iloc[0]), float(ev["lon"].iloc[0])
        cell = _cell_key(lat, lon)
        year = pd.Timestamp(ev["dt"].iloc[0]).year

        # Exclusion windows
        d0 = pd.Timestamp(ev["dt"].iloc[0]) - pd.Timedelta(days=3)
        d1 = pd.Timestamp(ev["dt_end"].iloc[0]) + pd.Timedelta(days=3)
        excluded = set(pd.date_range(d0, d1, freq="D"))

        # Nearby event exclusion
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
            selected.append({
                "event_id": ev_id, "date": d.date().isoformat(),
                "year": year, "month": d.month,
                "lat": lat, "lon": lon,
                "location": ev["location"].iloc[0] if "location" in ev.columns else "",
            })
            used.add((cell, d.date()))
            n += 1

    out = pd.DataFrame(selected)
    out.to_csv(WEATHER_DIR / "negative_samples.csv", index=False)
    print(f"Selected {len(out)} negative days across {out['event_id'].nunique()} cells")
    return out


def fetch_negative_windows(rate_limit_s=0.35):
    """Fetch IFS HRES windows for negative samples."""
    sel = pd.read_csv(WEATHER_DIR / "negative_samples.csv")
    out_dir = WEATHER_DIR / "ifs_neg"
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = WEATHER_DIR / "ifs_neg_manifest.csv"
    done = set()
    if manifest_path.exists():
        done = set(pd.read_csv(manifest_path)["sample_id"])

    rows = []
    new_fetches = 0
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
            rows.append({
                "sample_id": sample_id, "event_id": r["event_id"], "date": r["date"],
                "lat": r["lat"], "lon": r["lon"], "hours": len(df),
                "null_cells": int(df.isna().sum().sum()), "status": "ok",
            })
            new_fetches += 1
        except Exception as e:
            rows.append({
                "sample_id": sample_id, "event_id": r["event_id"], "date": r["date"],
                "lat": r["lat"], "lon": r["lon"], "hours": 0, "null_cells": 0,
                "status": f"error: {type(e).__name__}: {e}",
            })
        time.sleep(rate_limit_s)
        if new_fetches % 25 == 0 and new_fetches > 0:
            print(f"progress: {new_fetches} new negatives fetched", flush=True)

    if rows:
        new_m = pd.DataFrame(rows)
        if manifest_path.exists():
            old_m = pd.read_csv(manifest_path)
            combined = pd.concat([old_m, new_m], ignore_index=True)
            combined = combined.drop_duplicates("sample_id", keep="last")
        else:
            combined = new_m
        combined.to_csv(manifest_path, index=False)

    total_ok = sum(1 for r in rows if r["status"] == "ok")
    total_fail = sum(1 for r in rows if r["status"] != "ok")
    print(f"\nNew negatives: {total_ok} ok, {total_fail} failed")
    return pd.read_csv(manifest_path) if manifest_path.exists() else pd.DataFrame()


if __name__ == "__main__":
    import sys

    step = sys.argv[1] if len(sys.argv) > 1 else "all"

    if step in ("merge", "all"):
        print("=== Step 1: Merge events ===")
        events, locs = merge_events()

    if step in ("negatives", "all"):
        print("\n=== Step 2: Select negative days ===")
        events = pd.read_csv(EVENTS_DIR / "master_events_combined.csv")
        locs = pd.read_csv(EVENTS_DIR / "event_locations_combined.csv")
        select_negative_days(events, locs)

    if step in ("fetch", "all"):
        print("\n=== Step 3: Fetch negative windows ===")
        fetch_negative_windows()

    if step in ("build", "all"):
        print("\n=== Step 4: Build dataset ===")
        # Copy combined files as the working files
        combined_events = pd.read_csv(EVENTS_DIR / "master_events_combined.csv")
        combined_locs = pd.read_csv(EVENTS_DIR / "event_locations_combined.csv")

        # Temporarily replace for build_dataset
        import shutil
        orig_events = EVENTS_DIR / "master_events.csv"
        orig_locs = EVENTS_DIR / "event_locations.csv"
        shutil.copy2(orig_events, EVENTS_DIR / "master_events_backup.csv")
        shutil.copy2(orig_locs, EVENTS_DIR / "event_locations_backup.csv")
        combined_events.to_csv(orig_events, index=False)
        combined_locs.to_csv(orig_locs, index=False)

        from src.data.build_dataset import build_dataset
        from src.data.split_data import main as split_main

        for fs in ("v1", "v2"):
            out = PROCESSED_DIR / (f"dataset_raw_{fs}.csv" if fs == "v2" else "dataset_raw.csv")
            build_dataset(out, feature_set=fs)

        split_main()

        # Restore originals
        shutil.move(EVENTS_DIR / "master_events_backup.csv", orig_events)
        shutil.move(EVENTS_DIR / "event_locations_backup.csv", orig_locs)

    print("\nDone.")
