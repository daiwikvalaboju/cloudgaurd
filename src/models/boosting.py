from __future__ import annotations

import json

import numpy as np
import pandas as pd

from catboost import CatBoostClassifier
from lightgbm import LGBMClassifier
from xgboost import XGBClassifier

from src.config import MODELS_DIR, PROCESSED_DIR
from src.models.baselines import eval_at, load, metrics, pick_threshold

META = ["label", "event_id", "date", "year", "month", "location", "state", "lat", "lon", "sample_type", "split"]


def main() -> None:
    df, feats = load()
    train = df[df["split"] == "train"]
    val = df[df["split"] == "val"]
    test = df[df["split"] == "test"]
    X_tr, y_tr = train[feats], train["label"].values
    X_val, y_val = val[feats], val["label"].values
    X_te, y_te = test[feats], test["label"].values

    n_neg = int((y_tr == 0).sum())
    n_pos = int(y_tr.sum())
    scale = n_neg / n_pos
    print(f"scale_pos_weight = {scale:.1f}")

    models = {
        "XGBoost": XGBClassifier(
            n_estimators=400, learning_rate=0.05, max_depth=4,
            subsample=0.9, colsample_bytree=0.9,
            scale_pos_weight=scale, reg_lambda=1.0,
            eval_metric="aucpr", random_state=42, n_jobs=-1,
        ),
        "LightGBM": LGBMClassifier(
            n_estimators=400, learning_rate=0.05, num_leaves=31,
            max_depth=6, subsample=0.9, colsample_bytree=0.9,
            scale_pos_weight=scale, reg_lambda=1.0,
            random_state=42, n_jobs=-1, verbose=-1,
        ),
        "CatBoost": CatBoostClassifier(
            iterations=400, learning_rate=0.05, depth=5,
            auto_class_weights="Balanced", l2_leaf_reg=3.0,
            random_seed=42, verbose=False, allow_writing_files=False,
        ),
    }

    results = {}
    preds = {}
    for name, model in models.items():
        model.fit(X_tr, y_tr)
        p_val = model.predict_proba(X_val)[:, 1]
        p_te = model.predict_proba(X_te)[:, 1]
        sel = pick_threshold(y_val, p_val, y_te, p_te)
        results[name] = {
            "model": name,
            "scale_pos_weight": scale,
            "val_metrics": metrics(y_val, p_val),
            "test_metrics": metrics(y_te, p_te),
            "threshold": sel,
        }
        preds[name] = {"val": p_val.tolist(), "test": p_te.tolist()}
        v = sel["val"]; t = sel["test"]
        print(f"\n--- {name} ---")
        print(f"  chosen threshold (val F1-max): {sel['chosen_threshold']:.2f}")
        print(f"  VAL : PR-AUC={results[name]['val_metrics']['pr_auc']:.3f} "
              f"ROC-AUC={results[name]['val_metrics']['roc_auc']:.3f} | @t: "
              f"prec={v['precision']:.2f} rec={v['recall']:.2f} F1={v['f1']:.2f} "
              f"FNR={v['false_negative_rate']:.2f} FAR={v['false_alarm_rate']:.2f}")
        print(f"  TEST: PR-AUC={results[name]['test_metrics']['pr_auc']:.3f} "
              f"ROC-AUC={results[name]['test_metrics']['roc_auc']:.3f} | @t: "
              f"prec={t['precision']:.2f} rec={t['recall']:.2f} F1={t['f1']:.2f} "
              f"FNR={t['false_negative_rate']:.2f} FAR={t['false_alarm_rate']:.2f}")

    (MODELS_DIR / "boosting.json").write_text(json.dumps(results, indent=2))
    pd.DataFrame(preds).to_csv(MODELS_DIR / "boosting_predictions.csv", index=False)
    print(f"\nwrote {MODELS_DIR / 'boosting.json'} + predictions")


if __name__ == "__main__":
    main()
