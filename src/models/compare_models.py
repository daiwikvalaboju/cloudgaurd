#!/usr/bin/env python3
"""Compare 6 ML models for cloudburst risk prediction.

Models: LogisticRegression, DecisionTree, RandomForest, XGBoost, LightGBM, CatBoost
Uses v1 features (45) from the expanded India dataset.
Time-based train/val/test splits. No calibration (raw probabilities).
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import TimeSeriesSplit
from sklearn.tree import DecisionTreeClassifier

try:
    from xgboost import XGBClassifier
except ImportError:
    XGBClassifier = None

try:
    from lightgbm import LGBMClassifier
except ImportError:
    LGBMClassifier = None

try:
    from catboost import CatBoostClassifier
except ImportError:
    CatBoostClassifier = None

PROJECT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT / "data"
PROCESSED_DIR = DATA_DIR / "processed"
MODELS_DIR = PROJECT / "models"
REPORTS_DIR = PROJECT / "reports"

META_COLS = ["label", "event_id", "date", "year", "month", "location", "state",
             "lat", "lon", "sample_type", "split"]


def load_data():
    df = pd.read_csv(PROCESSED_DIR / "dataset_splits.csv")
    feat_cols = [c for c in df.columns if c not in META_COLS]
    train = df[df["split"] == "train"]
    val = df[df["split"] == "val"]
    test = df[df["split"] == "test"]
    return df, feat_cols, train, val, test


def get_models():
    models = {}

    models["LogisticRegression"] = LogisticRegression(
        max_iter=5000, class_weight="balanced", C=0.1, random_state=42,
        solver="lbfgs",
    )

    models["DecisionTree"] = DecisionTreeClassifier(
        max_depth=6, min_samples_leaf=10, class_weight="balanced", random_state=42
    )

    models["RandomForest"] = RandomForestClassifier(
        n_estimators=200, max_depth=8, min_samples_leaf=10,
        class_weight="balanced", random_state=42, n_jobs=-1
    )

    if XGBClassifier:
        models["XGBoost"] = XGBClassifier(
            n_estimators=200, max_depth=6, learning_rate=0.05,
            subsample=0.8, colsample_bytree=0.8,
            scale_pos_weight=10, eval_metric="aucpr",
            random_state=42, verbosity=0,
        )

    if LGBMClassifier:
        models["LightGBM"] = LGBMClassifier(
            n_estimators=200, max_depth=6, learning_rate=0.05,
            subsample=0.8, colsample_bytree=0.8,
            is_unbalance=True,
            random_state=42, verbose=-1,
        )

    if CatBoostClassifier:
        models["CatBoost"] = CatBoostClassifier(
            iterations=200, depth=6, learning_rate=0.05,
            auto_class_weights="Balanced",
            random_seed=42, verbose=0,
        )

    return models


def evaluate_model(name, model, X_train, y_train, X_val, y_val, X_test, y_test):
    """Train and evaluate a model on all splits."""
    model.fit(X_train, y_train)

    results = {"model": name, "train_size": len(X_train), "val_size": len(X_val), "test_size": len(X_test)}

    for split_name, X, y in [("train", X_train, y_train), ("val", X_val, y_val), ("test", X_test, y_test)]:
        if len(y) == 0 or y.sum() == 0:
            continue

        y_prob = model.predict_proba(X)[:, 1]
        y_pred = (y_prob >= 0.5).astype(int)

        results[f"{split_name}_roc_auc"] = round(float(roc_auc_score(y, y_prob)), 4)
        results[f"{split_name}_pr_auc"] = round(float(average_precision_score(y, y_prob)), 4)
        results[f"{split_name}_f1"] = round(float(f1_score(y, y_pred, zero_division=0)), 4)
        results[f"{split_name}_precision"] = round(float(precision_score(y, y_pred, zero_division=0)), 4)
        results[f"{split_name}_recall"] = round(float(recall_score(y, y_pred, zero_division=0)), 4)
        results[f"{split_name}_brier"] = round(float(brier_score_loss(y, y_prob)), 4)
        results[f"{split_name}_n_pos_pred"] = int(y_pred.sum())

        # Find threshold for 80% recall
        prec_arr, rec_arr, thresh_arr = precision_recall_curve(y, y_prob)
        idx_80 = np.where(rec_arr[:-1] >= 0.80)[0]
        if len(idx_80) > 0:
            best_idx = idx_80[np.argmax(prec_arr[:-1][idx_80])]
            results[f"{split_name}_threshold_80recall"] = round(float(thresh_arr[best_idx]), 4)
            results[f"{split_name}_precision_at_80recall"] = round(float(prec_arr[best_idx]), 4)
        else:
            results[f"{split_name}_threshold_80recall"] = None
            results[f"{split_name}_precision_at_80recall"] = None

    return results, model


def run_comparison():
    df, feat_cols, train, val, test = load_data()

    X_train = train[feat_cols].values
    y_train = train["label"].values
    X_val = val[feat_cols].values
    y_val = val["label"].values
    X_test = test[feat_cols].values
    y_test = test["label"].values

    print(f"Dataset: {len(train)} train, {len(val)} val, {len(test)} test")
    print(f"Features: {len(feat_cols)}")
    print(f"Positives: train={y_train.sum()}, val={y_val.sum()}, test={y_test.sum()}")
    print()

    models = get_models()
    all_results = []
    trained_models = {}

    for name, model in models.items():
        print(f"Training {name}...")
        results, fitted = evaluate_model(name, model, X_train, y_train, X_val, y_val, X_test, y_test)
        all_results.append(results)
        trained_models[name] = fitted
        print(f"  Val PR-AUC={results.get('val_pr_auc', 'N/A')}, "
              f"Test PR-AUC={results.get('test_pr_auc', 'N/A')}, "
              f"Test ROC-AUC={results.get('test_roc_auc', 'N/A')}")
        print()

    # Summary table
    print("=" * 90)
    print(f"{'Model':<25} {'Val PR-AUC':>10} {'Test PR-AUC':>12} {'Test ROC':>10} "
          f"{'Test F1':>8} {'Test Prec':>10} {'Test Recall':>10}")
    print("-" * 90)
    for r in sorted(all_results, key=lambda x: x.get("val_pr_auc", 0), reverse=True):
        print(f"{r['model']:<25} "
              f"{r.get('val_pr_auc', 0):>10.4f} "
              f"{r.get('test_pr_auc', 0):>12.4f} "
              f"{r.get('test_roc_auc', 0):>10.4f} "
              f"{r.get('test_f1', 0):>8.4f} "
              f"{r.get('test_precision', 0):>10.4f} "
              f"{r.get('test_recall', 0):>10.4f}")
    print("=" * 90)

    # Save results
    results_path = MODELS_DIR / "model_comparison.json"
    with open(results_path, "w") as f:
        json.dump({
            "timestamp": datetime.now().isoformat(),
            "dataset": {
                "train": len(train), "val": len(val), "test": len(test),
                "features": len(feat_cols),
                "positives": {"train": int(y_train.sum()), "val": int(y_val.sum()), "test": int(y_test.sum())},
            },
            "results": all_results,
        }, f, indent=2)
    print(f"\nResults saved to {results_path}")

    # Feature importance for tree models
    for name in ["XGBoost", "LightGBM", "CatBoost", "RandomForest"]:
        if name in trained_models:
            model = trained_models[name]
            if hasattr(model, "feature_importances_"):
                imp = model.feature_importances_
                feat_imp = sorted(zip(feat_cols, imp), key=lambda x: -x[1])
                print(f"\nTop 10 features for {name}:")
                for fn, fi in feat_imp[:10]:
                    print(f"  {fn:<40} {fi:.4f}")

    return all_results, trained_models


if __name__ == "__main__":
    run_comparison()
