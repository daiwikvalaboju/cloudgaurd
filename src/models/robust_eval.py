from __future__ import annotations

"""Robust model-comparison protocol (Phase 11 improvement).

Repeated leave-one-year-out (LOO) cross-validation over TRAIN years only
(2018-2021 eval; fit on earlier train years). Each fold is repeated over
multiple seeds for stochastic models, so we can report mean +/- std and a
coefficient of variation for PR-AUC instead of a single 4-fold mean.

Metrics per fold x seed:
  - discrimination (threshold-free): PR-AUC, ROC-AUC, Brier
  - operating point: F1-max threshold tuned IN-SAMPLE on the fit set
    (never on the eval year; never on the 2022 validation or 2023-24 test),
    then precision / recall / F1 / FNR / FAR evaluated on the eval year.

Selection rule (documented, transparent):
  1. require mean recall@op >= 0.30 (early-warning floor; guards against
     picking a model that maximises PR-AUC by being conservative);
  2. rank by mean PR-AUC;
  3. tie-break on stability: lowest coefficient of variation of PR-AUC.
If no model reaches the recall floor, the max-PR-AUC model is chosen and the
fact is reported.

The final test split (2023-24) is NEVER touched here.
"""

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier
from lightgbm import LGBMClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier
from xgboost import XGBClassifier

from src.config import MODELS_DIR, PROCESSED_DIR
from src.models.baselines import eval_at, metrics

warnings.filterwarnings("ignore")

META = ["label", "event_id", "date", "year", "month", "location", "state",
        "lat", "lon", "sample_type", "split"]

EVAL_YEARS = [2018, 2019, 2020, 2021]
TRAIN_START = 2017
SEEDS = [0, 1, 2, 3, 4]
RECALL_FLOOR = 0.30


def make_models(seed: int) -> dict:
    return {
        "LogisticRegression": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(class_weight="balanced", max_iter=3000, C=1.0)),
        ]),
        "DecisionTree": Pipeline([
            ("clf", DecisionTreeClassifier(class_weight="balanced", max_depth=5,
                                           min_samples_leaf=5, random_state=42)),
        ]),
        "RandomForest": Pipeline([
            ("clf", RandomForestClassifier(class_weight="balanced", n_estimators=300,
                                           min_samples_leaf=2, max_features="sqrt",
                                           n_jobs=-1, random_state=seed)),
        ]),
        "XGBoost": XGBClassifier(n_estimators=400, learning_rate=0.05, max_depth=4,
                                 subsample=0.9, colsample_bytree=0.9,
                                 scale_pos_weight=10.0, reg_lambda=1.0,
                                 eval_metric="aucpr", random_state=seed, n_jobs=-1),
        "LightGBM": LGBMClassifier(n_estimators=400, learning_rate=0.05, num_leaves=31,
                                   max_depth=6, subsample=0.9, colsample_bytree=0.9,
                                   scale_pos_weight=10.0, reg_lambda=1.0,
                                   random_state=seed, n_jobs=-1, verbose=-1),
        "CatBoost": CatBoostClassifier(iterations=400, learning_rate=0.05, depth=5,
                                       auto_class_weights="Balanced", l2_leaf_reg=3.0,
                                       random_seed=seed, verbose=False,
                                       allow_writing_files=False),
    }


def load(feature_set: str) -> tuple[pd.DataFrame, list[str]]:
    if feature_set == "v2":
        df = pd.read_csv(PROCESSED_DIR / "dataset_raw_v2.csv")
        feats = [c for c in df.columns if c not in META]
    else:
        df = pd.read_csv(PROCESSED_DIR / "dataset_splits.csv")
        feats = json.loads((PROCESSED_DIR / "feature_names.json").read_text())
    return df, feats


def run_fold(df: pd.DataFrame, feats: list[str], model_name: str, seed: int,
             eval_year: int) -> dict:
    tr = df[(df["year"].astype(int) >= TRAIN_START) & (df["year"].astype(int) <= eval_year - 1)]
    te = df[df["year"].astype(int) == eval_year]
    model = make_models(seed)[model_name]
    model.fit(tr[feats], tr["label"])
    p_te = model.predict_proba(te[feats])[:, 1]
    m = metrics(te["label"].values, p_te)
    # in-sample F1-max threshold on the fit set (comparative operating point)
    p_tr = model.predict_proba(tr[feats])[:, 1]
    best_t, best_f1 = 0.05, -1.0
    for t in np.linspace(0.01, 0.95, 95):
        e = eval_at(tr["label"].values, p_tr, t)
        if e["f1"] > best_f1:
            best_t, best_f1 = t, e["f1"]
    op = eval_at(te["label"].values, p_te, best_t)
    return {
        "model": model_name, "eval_year": eval_year, "seed": seed,
        "pr_auc": m["pr_auc"], "roc_auc": m["roc_auc"], "brier": m["brier"],
        "op_threshold": best_t, "precision": op["precision"], "recall": op["recall"],
        "f1": op["f1"], "fnr": op["false_negative_rate"], "far": op["false_alarm_rate"],
        "tp": op["tp"], "fp": op["fp"], "fn": op["fn"], "tn": op["tn"],
        "n_pos": m["n_pos"],
    }


def summarize(rows: list[dict]) -> list[dict]:
    df = pd.DataFrame(rows)
    agg = df.groupby("model").agg(
        pr_auc_mean=("pr_auc", "mean"), pr_auc_std=("pr_auc", "std"),
        roc_mean=("roc_auc", "mean"), brier_mean=("brier", "mean"),
        recall_mean=("recall", "mean"), fnr_mean=("fnr", "mean"),
        far_mean=("far", "mean"), f1_mean=("f1", "mean"),
        folds=("eval_year", "count"), n_pos=("n_pos", "mean"),
    ).reset_index()
    agg["pr_auc_cv"] = (agg["pr_auc_std"] / agg["pr_auc_mean"]).fillna(np.inf)
    agg = agg.sort_values("pr_auc_mean", ascending=False)
    out = []
    for _, r in agg.iterrows():
        out.append({
            "model": r["model"], "folds": int(r["folds"]),
            "n_pos_mean": round(float(r["n_pos"]), 1),
            "pr_auc_mean": float(r["pr_auc_mean"]),
            "pr_auc_std": float(r["pr_auc_std"]),
            "pr_auc_cv": float(r["pr_auc_cv"]),
            "roc_auc_mean": float(r["roc_mean"]),
            "brier_mean": float(r["brier_mean"]),
            "recall_mean": float(r["recall_mean"]),
            "fnr_mean": float(r["fnr_mean"]),
            "far_mean": float(r["far_mean"]),
            "f1_mean": float(r["f1_mean"]),
        })
    return out


def select(summary: list[dict]) -> tuple[str, str]:
    meets_floor = [s for s in summary if s["recall_mean"] >= RECALL_FLOOR]
    pool = meets_floor if meets_floor else summary
    pool = sorted(pool, key=lambda s: (s["pr_auc_mean"], -s["pr_auc_cv"]), reverse=True)
    best = pool[0]["model"]
    note = (f"recall floor {RECALL_FLOOR} met" if meets_floor
            else f"recall floor {RECALL_FLOOR} NOT met by any model; fell back to max PR-AUC")
    return best, note


def main(feature_set: str) -> None:
    df, feats = load(feature_set)
    print(f"=== robust LOO-CV (x{len(SEEDS)} seeds) feature set {feature_set} | "
          f"{len(feats)} features ===")
    rows = []
    for eval_year in EVAL_YEARS:
        for name in make_models(0).keys():
            for seed in SEEDS:
                rows.append(run_fold(df, feats, name, seed, eval_year))
    summary = summarize(rows)
    for s in summary:
        print(f"  {s['model']:20s} PR-AUC={s['pr_auc_mean']:.3f}±{s['pr_auc_std']:.3f} "
              f"(cv={s['pr_auc_cv']:.2f}) ROC={s['roc_auc_mean']:.3f} Brier={s['brier_mean']:.3f} "
              f"| @op rec={s['recall_mean']:.3f} FNR={s['fnr_mean']:.3f} FAR={s['far_mean']:.3f} "
              f"F1={s['f1_mean']:.3f}")
    best, note = select(summary)
    print(f"  -> SELECTED: {best} ({note})")
    (MODELS_DIR / f"robust_eval_{feature_set}.json").write_text(json.dumps(
        {"feature_set": feature_set, "n_features": len(feats),
         "protocol": "repeated leave-one-year-out on train years 2018-2021 "
                     f"(fit < eval, {len(SEEDS)} seeds), in-sample F1-max op threshold",
         "recall_floor": RECALL_FLOOR, "selected": best, "selection_note": note,
         "summary": summary, "rows": rows}, indent=2))
    print(f"wrote {MODELS_DIR / f'robust_eval_{feature_set}.json'}")
    return best


if __name__ == "__main__":
    fs = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in ("v1", "v2") else "v2"
    main(fs)
