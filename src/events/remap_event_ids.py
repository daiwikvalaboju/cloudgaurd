"""Remap event_id keys across downstream artifacts after merge_events.py
regenerated master_events.csv (one extra merge: khanduri#17 + pareta#13,
Okhimath 1998). Preserves parquet/CSV consistency without re-fetching.

Matching is exact on (location, date) between the old geocode manifest and the
new master_events.csv; the two Okhimath rows (old CB0018 Bhenti, old CB0147
Okhimath-null-date) both resolve to the new merged row CB0018.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.config import EVENTS_DIR, WEATHER_DIR

NEW_MASTER = pd.read_csv(EVENTS_DIR / "master_events.csv")


def build_map(old: pd.DataFrame) -> dict[str, str]:
    new = NEW_MASTER.copy()
    new["key"] = new["location"].fillna("").str.lower().str.strip() + "|" + new["date"].fillna("").astype(str)
    new_lookup = new.drop_duplicates("key").set_index("key")["event_id"].to_dict()
    old_map: dict[str, str] = {}
    for _, r in old.iterrows():
        key = str(r["location"]).lower().strip() + "|" + ("" if pd.isna(r["date"]) else str(r["date"]))
        mapped = new_lookup.get(key)
        if mapped is None:
            # merged-away rows (Bhenti-Paundar khanduri-only, Okhimath null-date)
            if "bhenti" in key or "okhimath-rudraprayag|" == key:
                mapped = new_lookup.get("okhimath-rudraprayag|1998-08-11")
        old_map[str(r["event_id"])] = mapped or ""
    return old_map


def main() -> None:
    old_locs = pd.read_csv(EVENTS_DIR / "event_locations.csv")
    id_map = build_map(old_locs)
    unresolved = {k for k, v in id_map.items() if not v}
    print(f"old ids: {len(id_map)}  unmapped: {len(unresolved)} -> {sorted(unresolved) or 'none'}")

    # 1) positive weather parquets + manifest
    man = pd.read_csv(WEATHER_DIR / "ifs_manifest.csv")
    man["new_id"] = man["event_id"].map(id_map)
    assert man["new_id"].notna().all() and man["new_id"].ne("").all(), "manifest mapping failed"
    for old, new in zip(man["event_id"], man["new_id"]):
        src = WEATHER_DIR / "ifs" / f"{old}.parquet"
        dst = WEATHER_DIR / "ifs" / f"{new}.parquet"
        if src.exists():
            src.rename(dst)
    man["event_id"] = man["new_id"]
    man.drop(columns=["new_id"]).to_csv(WEATHER_DIR / "ifs_manifest.csv", index=False)
    print(f"renamed {len(man)} positive parquets; manifest rewritten")

    # 2) negative manifest event_id
    neg = pd.read_csv(WEATHER_DIR / "ifs_neg_manifest.csv")
    neg["event_id"] = neg["event_id"].map(id_map)
    assert neg["event_id"].notna().all(), "negative mapping failed"
    neg.to_csv(WEATHER_DIR / "ifs_neg_manifest.csv", index=False)
    print(f"negative manifest rewritten ({len(neg)} rows, sample_id filenames unchanged)")

    # 3) geocoded locations: new ids + refreshed dates
    locs = old_locs.copy()
    locs["event_id"] = locs["event_id"].map(id_map)
    locs["date"] = locs["event_id"].map(NEW_MASTER.set_index("event_id")["date"])
    assert locs["event_id"].notna().all() and locs["date"].notna().all(), "locations mapping failed"
    assert locs["event_id"].is_unique
    locs.to_csv(EVENTS_DIR / "event_locations.csv", index=False)
    print(f"event_locations rewritten ({len(locs)} rows, {locs['coord_source'].ne('unresolved').sum()} geocoded)")


if __name__ == "__main__":
    main()
