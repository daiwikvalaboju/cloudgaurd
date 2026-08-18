from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    brier_score_loss,
    confusion_matrix,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

from src.config import MODELS_DIR, PROCESSED_DIR, REPORTS_DIR

META = ["label", "event_id", "date", "year", "month", "location", "state", "lat", "lon", "sample_type", "split"]


def load() -> tuple[pd.DataFrame, list[str]]:
    df = pd.read_csv(PROCESSED_DIR / "dataset_splits.csv")
    feats = json.loads((PROCESSED_DIR / "feature_names.json").read_text())
    return df, feats


def metrics(y, p) -> dict:
    y = np.asarray(y); p = np.asarray(p)
    prec, rec, thr = precision_recall_curve(y, p)
    pr_auc = float(-np.trapezoid(prec, rec)) if hasattr(np, "trapezoid") else float(-np.trapz(prec, rec))
    return {
        "n": int(len(y)), "n_pos": int(y.sum()),
        "pr_auc": pr_auc,
        "roc_auc": float(roc_auc_score(y, p)) if y.sum() and (y == 0).sum() else float("nan"),
        "brier": float(brier_score_loss(y, p)),
        "prec_thr": prec.tolist(), "rec_thr": rec.tolist(), "thr": thr.tolist(),
    }


def eval_at(y, p, thr: float) -> dict:
    y = np.asarray(y); p = np.asarray(p)
    pred = p >= thr
    tn, fp, fn, tp = confusion_matrix(y, pred).ravel()
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    acc = (tp + tn) / len(y)
    far = fp / (fp + tp) if (fp + tp) else 0.0  # false alarm rate among alarms
    return {"threshold": float(thr), "precision": float(prec), "recall": float(rec),
            "f1": float(f1), "accuracy": float(acc), "false_alarm_rate": float(far),
            "tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn),
            "false_negative_rate": float(fn / (fn + tp)) if (fn + tp) else 0.0}


def pick_threshold(y_val, p_val, y_test=None, p_test=None) -> dict:
    """Choose threshold maximizing F1 on validation only; return test eval once."""
    best, best_f1 = 0.5, -1.0
    for t in np.linspace(0.05, 0.95, 91):
        e = eval_at(y_val, p_val, t)
        if e["f1"] > best_f1:
            best, best_f1 = t, e["f1"]
    return {"val": eval_at(y_val, p_val, best), "test": eval_at(y_test, p_test, best),
            "chosen_threshold": best}


def main() -> None:
    df, feats = load()
    train = df[df["split"] == "train"]
    val = df[df["split"] == "val"]
    test = df[df["split"] == "test"]
    X_tr, y_tr = train[feats], train["label"].values
    X_val, y_val = val[feats], val["label"].values
    X_te, y_te = test[feats], test["label"].values

    base_rate = float(y_tr.mean())
    print(f"train n={len(train)} pos={y_tr.sum()} (base rate={base_rate:.3f}) "
          f"| val pos={y_val.sum()} | test pos={y_te.sum()}")

    models = {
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
                                           n_jobs=-1, random_state=42)),
        ]),
    }

    results = {}
    for name, pipe in models.items():
        pipe.fit(X_tr, y_tr)
        p_val = pipe.predict_proba(X_val)[:, 1]
        p_te = pipe.predict_proba(X_te)[:, 1]
        sel = pick_threshold(y_val, p_val, y_te, p_te)
        results[name] = {
            "model": name,
            "val_metrics": metrics(y_val, p_val),
            "test_metrics": metrics(y_te, p_te),
            "threshold": sel,
        }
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

    (MODELS_DIR / "baselines.json").write_text(json.dumps(results, indent=2))
    print(f"\nwrote {MODELS_DIR / 'baselines.json'}")


if __name__ == "__main__":
    main()
