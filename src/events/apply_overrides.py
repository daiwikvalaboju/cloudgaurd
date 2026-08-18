from __future__ import annotations

import pandas as pd

from src.config import EVENTS_DIR


def apply_overrides() -> None:
    """Apply manually-researched coordinates to event_locations.csv."""
    locs_path = EVENTS_DIR / "event_locations.csv"
    over_path = EVENTS_DIR / "manual_overrides.csv"
    locs = pd.read_csv(locs_path)
    over = pd.read_csv(over_path)

    over = over.set_index("event_id")
    for i, row in locs.iterrows():
        if row["event_id"] in over.index:
            o = over.loc[row["event_id"]]
            if pd.isna(row.get("lat")):
                source = "manual"
            else:
                source = f"{row['coord_source']}+manual"
            locs.at[i, "lat"] = float(o["lat"])
            locs.at[i, "lon"] = float(o["lon"])
            locs.at[i, "coord_source"] = source
            locs.at[i, "geocode_query"] = o["note"]
            locs.at[i, "osm_name"] = o["note"]

    locs.to_csv(locs_path, index=False)
    n = len(over)
    print(f"applied {n} manual overrides -> {locs_path}")
    print(locs["coord_source"].value_counts().to_string())


if __name__ == "__main__":
    apply_overrides()
