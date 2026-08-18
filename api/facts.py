"""Single source of truth for every number the CloudGuard website displays.

Each figure is derived from an artifact on disk, so the site cannot drift out of
sync with the data and model it actually ships.

Three scopes are kept deliberately separate. Conflating them is exactly how the
previously hardcoded figures went wrong:

  CATALOG  the historical event list served by /api/events
           (data/cloudburst_events_*_india.csv)
  DATASET  the current ML splits (data/processed/dataset_splits.csv)
  MODEL    what the *deployed* model (models/final_model.pkl) actually saw,
           read from models/final_eval.json

The catalog and the splits were both expanded after the deployed model was
trained, so MODEL counts are smaller than DATASET counts. They must never be
mixed: quoting the model's PR-AUC next to the current dataset's test size
implies the model was evaluated on samples it never saw.
"""

from __future__ import annotations

import json
from functools import lru_cache

import pandas as pd

from src.config import DATA_DIR, MODELS_DIR

# The dataset the deployed model was built from, before the India-wide
# expansion. Source: reports/phase2-dataset.md 2.7 -- "814 rows = 74 positives
# + 740 negatives (10:1)". Recorded here because final_eval.json stores only
# the validation and test folds; the train fold is recovered by subtraction.
_MODEL_DATASET_TOTAL = 814
_MODEL_DATASET_POSITIVES = 74

HIMALAYAN_STATES = {"UK", "HP", "JK", "LA"}


@lru_cache(maxsize=1)
def catalog() -> dict:
    """Counts for the event catalog served by /api/events."""
    verified = pd.read_csv(DATA_DIR / "cloudburst_events_verified_india.csv")
    unconfirmed = pd.read_csv(DATA_DIR / "cloudburst_events_unconfirmed_india.csv")

    def by_region(df: pd.DataFrame) -> dict:
        return {str(k): int(v) for k, v in df["region"].value_counts().items()}

    return {
        "verified": len(verified),
        "unconfirmed": len(unconfirmed),
        "total": len(verified) + len(unconfirmed),
        "verified_by_region": by_region(verified),
        "unconfirmed_by_region": by_region(unconfirmed),
        "date_range": f"{verified['date'].min()[:4]}-{verified['date'].max()[:4]}",
        "with_coordinates": int(verified["latitude"].notna().sum()),
    }


@lru_cache(maxsize=1)
def dataset() -> dict:
    """Composition of the current ML splits.

    Note this is *not* what the deployed model trained on -- see model_facts().
    The `excluded` split holds samples outside the model's 2017-2024 window.
    """
    df = pd.read_csv(DATA_DIR / "processed" / "dataset_splits.csv")

    def summarise(sub: pd.DataFrame) -> dict:
        pos = int(sub["label"].sum())
        years = sub["year"]
        return {
            "n": len(sub),
            "positives": pos,
            "negatives": len(sub) - pos,
            "years": f"{int(years.min())}-{int(years.max())}",
        }

    splits = {str(name): summarise(sub) for name, sub in df.groupby("split")}
    positives = df[df["label"] == 1]
    himalayan = int(positives["state"].isin(HIMALAYAN_STATES).sum())

    return {
        "total": len(df),
        "positives": int(df["label"].sum()),
        "negatives": len(df) - int(df["label"].sum()),
        "splits": splits,
        "positives_by_state": {
            str(k): int(v) for k, v in positives["state"].value_counts().items()
        },
        "himalayan_positives": himalayan,
        "non_himalayan_positives": len(positives) - himalayan,
    }


@lru_cache(maxsize=1)
def model_facts() -> dict:
    """What the deployed model was trained and evaluated on, and how it scored.

    Every figure comes from models/final_eval.json, so the metrics and the
    sample counts they were computed over always agree.
    """
    eval_data = json.loads((MODELS_DIR / "final_eval.json").read_text())
    val = eval_data["val_metrics_raw"]
    test = eval_data["test_metrics_raw"]

    val_n, val_pos = int(val["n"]), int(val["n_pos"])
    test_n, test_pos = int(test["n"]), int(test["n_pos"])
    train_n = _MODEL_DATASET_TOTAL - val_n - test_n
    train_pos = _MODEL_DATASET_POSITIVES - val_pos - test_pos

    def operating_point(key: str, label: str) -> dict:
        op = eval_data[key]
        return {
            "name": label,
            "threshold": op["threshold"],
            "precision": round(op["precision"], 3),
            "recall": round(op["recall"], 3),
            "f1": round(op["f1"], 3),
            "false_negative_rate": round(op["false_negative_rate"], 3),
            "false_alarm_rate": round(op["false_alarm_rate"], 3),
            "tp": op["tp"],
            "fp": op["fp"],
            "fn": op["fn"],
            "tn": op["tn"],
        }

    return {
        "name": eval_data["selected_model"],
        "selection_method": eval_data["selection_basis"],
        "train": {"n": train_n, "positives": train_pos, "negatives": train_n - train_pos},
        "validation": {"n": val_n, "positives": val_pos, "negatives": val_n - val_pos},
        "test": {"n": test_n, "positives": test_pos, "negatives": test_n - test_pos},
        "test_metrics": {
            "pr_auc": round(test["pr_auc"], 3),
            "roc_auc": round(test["roc_auc"], 3),
            "brier": round(test["brier"], 3),
            "base_rate": round(test_pos / test_n, 3),
            "test_positives": test_pos,
            "test_total": test_n,
        },
        "operating_points": [
            operating_point("test_at_f1_thr", "F1-max"),
            operating_point("test_at_recall0.7_thr", "Max-recall"),
        ],
        "precision_at_natural_base_rate": {
            rate: round(value, 3)
            for rate, value in eval_data["adjusted_precision_by_base_rate"]["f1"].items()
        },
    }


def is_model_stale() -> bool:
    """True when the ML splits have grown since the deployed model was fitted.

    When this holds, the site must not present dataset counts as if the model
    had been trained on them.
    """
    m = model_facts()
    return dataset()["total"] != m["train"]["n"] + m["validation"]["n"] + m["test"]["n"]
