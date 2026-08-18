from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.config import PROCESSED_DIR

META = ["label", "event_id", "date", "year", "month", "location", "state", "lat", "lon", "sample_type", "split"]

# Strict time-based split. Years never overlap between splits -> no temporal leakage.
# Validation year 2022 has few positives (7); documented caveat.
SPLIT_BY_YEAR = {
    "train": (2017, 2021),
    "val": (2022, 2022),
    "test": (2023, 2024),
}


def assign_split(year: int) -> str:
    for name, (lo, hi) in SPLIT_BY_YEAR.items():
        if lo <= year <= hi:
            return name
    return "excluded"


def main() -> None:
    df = pd.read_csv(PROCESSED_DIR / "dataset_raw.csv")
    df["split"] = df["year"].astype(int).map(assign_split)

    out = PROCESSED_DIR / "dataset_splits.csv"
    df.to_csv(out, index=False)

    feats = [c for c in df.columns if c not in META]
    feat_path = PROCESSED_DIR / "feature_names.json"
    feat_path.write_text(json.dumps(feats, indent=2))

    print(f"wrote {out}  ({len(df)} rows)")
    print("\nsplit composition (pos/neg):")
    for name in ["train", "val", "test"]:
        s = df[df["split"] == name]
        print(f"  {name:6s}: n={len(s):4d}  pos={int((s['label']==1).sum()):3d}  neg={int((s['label']==0).sum()):3d}")
    excl = df[df["split"] == "excluded"]
    if len(excl):
        print(f"  excluded: {len(excl)}")
    print(f"\nfeatures: {len(feats)}")
    print("\nnegatives per positive by split:")
    for name in ["train", "val", "test"]:
        s = df[df["split"] == name]
        print(f"  {name:6s}: {int((s['label']==1).sum())} pos -> {int((s['label']==0).sum())} neg "
              f"({(s['label']==0).sum()/max(1,(s['label']==1).sum()):.1f}x)")


if __name__ == "__main__":
    main()
