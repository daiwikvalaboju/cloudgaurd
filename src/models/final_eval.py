from __future__ import annotations

import json
import pickle
import warnings

import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve, IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import brier_score_loss

from catboost import CatBoostClassifier
from lightgbm import LGBMClassifier
from xgboost import XGBClassifier

from src.config import MODELS_DIR, PROCESSED_DIR, REPORTS_DIR
from src.models.baselines import eval_at, load, metrics, pick_threshold

META = ["label", "event_id", "date", "year", "month", "location", "state", "lat", "lon", "sample_type", "split"]
warnings.filterwarnings("ignore")


def make_models(scale: float) -> dict:
    return {
        "LogisticRegression": LogisticRegression(class_weight="balanced", max_iter=3000, C=1.0),
        "RandomForest": RandomForestClassifier(class_weight="balanced", n_estimators=300,
                                               min_samples_leaf=2, max_features="sqrt",
                                               n_jobs=-1, random_state=42),
        "XGBoost": XGBClassifier(n_estimators=400, learning_rate=0.05, max_depth=4,
                                 subsample=0.9, colsample_bytree=0.9, scale_pos_weight=scale,
                                 reg_lambda=1.0, eval_metric="aucpr", random_state=42, n_jobs=-1),
        "LightGBM": LGBMClassifier(n_estimators=400, learning_rate=0.05, num_leaves=31,
                                   max_depth=6, subsample=0.9, colsample_bytree=0.9,
                                   scale_pos_weight=scale, reg_lambda=1.0,
                                   random_state=42, n_jobs=-1, verbose=-1),
        "CatBoost": CatBoostClassifier(iterations=400, learning_rate=0.05, depth=5,
                                       auto_class_weights="Balanced", l2_leaf_reg=3.0,
                                       random_seed=42, verbose=False, allow_writing_files=False),
    }


def walk_forward_cv(df: pd.DataFrame, feats: list[str]) -> pd.DataFrame:
    """Time-aware CV on train years only: fit on years < y, eval on year y."""
    years = sorted(df["year"].astype(int).unique())
    train_years = [y for y in years if y <= 2021]
    scale = 10.0
    rows = []
    for y in train_years[1:]:
        tr = df[(df["year"] <= y - 1) & (df["year"] >= 2017)]
        te = df[df["year"] == y]
        if te.empty or (te["label"] == 1).sum() == 0:
            continue
        for name, model in make_models(scale).items():
            try:
                model.fit(tr[feats], tr["label"])
                p = model.predict_proba(te[feats])[:, 1]
                m = metrics(te["label"].values, p)
                rows.append({"fold_year": y, "model": name, "pr_auc": m["pr_auc"],
                             "roc_auc": m["roc_auc"], "n_pos": int(te["label"].sum())})
            except Exception as e:
                rows.append({"fold_year": y, "model": name, "pr_auc": None,
                             "roc_auc": None, "n_pos": int(te["label"].sum()), "error": str(e)})
    res = pd.DataFrame(rows)
    summary = res.groupby("model").agg(pr_auc_mean=("pr_auc", "mean"),
                                       roc_auc_mean=("roc_auc", "mean"),
                                       folds=("fold_year", "count")).sort_values("pr_auc_mean", ascending=False)
    return res, summary


def precision_at_base_rate(y, p, t, q, b):
    """Bayes-adjusted precision at a realistic base rate.

    p are model probabilities calibrated on data with base rate b. For a
    threshold t the expected precision when the true event base rate is q is

        prec(q) = mean( LR(p_i)*q / (LR(p_i)*q + 1 - q) ) over flagged i,

    where LR(p_i) = (p_i/(1-p_i)) * ((1-b)/b) removes the sampling base rate
    and re-applies q. Reported alongside raw precision (which uses the
    test-split base rate and is therefore inflated relative to operations).
    """
    p = np.asarray(p)
    flagged = p >= t
    if not flagged.any():
        return 0.0
    p_f = p[flagged]
    lr = (p_f / (1.0 - p_f)) * ((1.0 - b) / b)
    return float((lr * q / (lr * q + 1.0 - q)).mean())


def main() -> None:
    # Frozen selection from the robust protocol (repeated LOO-CV, train years only).
    sel = json.loads((MODELS_DIR / "robust_eval_v1.json").read_text())
    best_model = sel["selected"]
    df, feats = load()
    train = df[df["split"] == "train"]
    val = df[df["split"] == "val"]
    test = df[df["split"] == "test"]
    X_tr, y_tr = train[feats], train["label"].values
    X_val, y_val = val[feats], val["label"].values
    X_te, y_te = test[feats], test["label"].values

    print(f"model selected by robust protocol: {best_model} "
          f"({sel['selection_note']})")

    # ---- fit selected model on full train ----
    scale = 10.0
    model = make_models(scale)[best_model]
    model.fit(X_tr, y_tr)
    p_val = model.predict_proba(X_val)[:, 1]
    p_te = model.predict_proba(X_te)[:, 1]

    # ---- calibration on VALIDATION only; choose by OUT-OF-SAMPLE val Brier ----
    # (in-sample Brier favours the flexible isotonic; 3-fold CV on val avoids
    # that bias. The 2023-24 test set is untouched until the final evaluation.)
    from sklearn.model_selection import StratifiedKFold
    p_val_2d = p_val.reshape(-1, 1)
    skf = StratifiedKFold(n_splits=3, shuffle=True, random_state=0)
    cal_options = {"raw": None,
                   "platt": LogisticRegression(max_iter=1000),
                   "isotonic": IsotonicRegression(out_of_bounds="clip")}
    oos_brier = {"raw": brier_score_loss(y_val, p_val)}
    for name, cal_cls in [("platt", LogisticRegression), ("isotonic", IsotonicRegression)]:
        preds = np.zeros_like(p_val)
        for tr_idx, va_idx in skf.split(p_val_2d, y_val):
            c = cal_cls(max_iter=1000) if name == "platt" else cal_cls(out_of_bounds="clip")
            c.fit(p_val_2d[tr_idx], y_val[tr_idx])
            preds[va_idx] = c.predict(p_val_2d[va_idx])
        oos_brier[name] = brier_score_loss(y_val, preds)
    cal_name = min(oos_brier, key=oos_brier.get)
    fitted = {}
    for name, cal in cal_options.items():
        if cal is None:
            fitted[name] = ("raw", p_val, p_te)
            continue
        cal.fit(p_val_2d, y_val)
        fitted[name] = (name, cal.predict(p_val_2d), cal.predict(p_te.reshape(-1, 1)))
    p_val_cal, p_te_cal = fitted[cal_name][1], fitted[cal_name][2]
    print(f"calibration (OOS val Brier): raw={oos_brier['raw']:.4f} "
          f"platt={oos_brier['platt']:.4f} isotonic={oos_brier['isotonic']:.4f} "
          f"-> chose {cal_name}")

    # ---- thresholds on VALIDATION calibrated probs ----
    thr_f1 = pick_threshold(y_val, p_val_cal, y_te, p_te_cal)
    # recall-targeted: lowest threshold on VAL with recall >= 0.7 (user priority)
    tgt_t = None
    max_rec, max_rec_t = 0.0, None
    for t in np.linspace(0.01, 0.99, 981):
        e = eval_at(y_val, p_val_cal, t)
        if e["recall"] >= 0.7 and tgt_t is None:
            tgt_t = t
        if e["recall"] > max_rec:
            max_rec, max_rec_t = e["recall"], t
    print(f"\n--- {best_model} (selected model, {cal_name}-calibrated) ---")
    print(f"threshold F1-max (val): {thr_f1['chosen_threshold']:.2f}")
    print(f"  TEST @ F1-max: prec={thr_f1['test']['precision']:.2f} "
          f"rec={thr_f1['test']['recall']:.2f} F1={thr_f1['test']['f1']:.2f} "
          f"FNR={thr_f1['test']['false_negative_rate']:.2f} FAR={thr_f1['test']['false_alarm_rate']:.2f}")
    print(f"max achievable VAL recall = {max_rec:.2f} @ t={max_rec_t:.2f}")
    if tgt_t is not None:
        print(f"threshold recall>=0.7 on val: {tgt_t:.2f}")
        test_rec = eval_at(y_te, p_te_cal, tgt_t)
        print(f"  TEST @ recall-tgt: prec={test_rec['precision']:.2f} rec={test_rec['recall']:.2f} "
              f"F1={test_rec['f1']:.2f} FNR={test_rec['false_negative_rate']:.2f} FAR={test_rec['false_alarm_rate']:.2f}")
    else:
        test_rec = eval_at(y_te, p_te_cal, max_rec_t)
        print(f"  recall>=0.7 NOT achievable on val (only {max_rec:.2f}); using max-recall "
              f"threshold {max_rec_t:.2f} on test: prec={test_rec['precision']:.2f} "
              f"rec={test_rec['recall']:.2f} FNR={test_rec['false_negative_rate']:.2f} "
              f"FAR={test_rec['false_alarm_rate']:.2f}")
    # Discrimination is calibration-invariant (and isotonic is degenerate on
    # this tiny val set), so PR-AUC / ROC-AUC are reported from RAW scores;
    # Brier and operating points use the selected calibrated probabilities.
    tm_raw = metrics(y_te, p_te)
    vm_raw = metrics(y_val, p_val)
    tm = metrics(y_te, p_te_cal)
    vm = metrics(y_val, p_val_cal)
    print(f"  TEST PR-AUC={tm_raw['pr_auc']:.3f} ROC-AUC={tm_raw['roc_auc']:.3f} "
          f"Brier(raw)={tm_raw['brier']:.3f} Brier({cal_name})={tm['brier']:.3f}")

    # ---- calibration ----
    try:
        f_frac, t_frac = calibration_curve(y_te, p_te_cal, n_bins=5)
        cal = list(zip(f_frac.tolist(), t_frac.tolist()))
    except Exception as e:
        cal = []
        print("calibration_curve failed:", e)

    # ---- feature importance ----
    if hasattr(model, "feature_importances_"):
        fi = pd.Series(model.feature_importances_, index=feats).sort_values(ascending=False)
        top_feats = fi.head(15).to_dict()
    elif hasattr(model, "coef_"):
        top_feats = pd.Series(np.abs(model.coef_[0]), index=feats).sort_values(ascending=False).head(15).to_dict()
    else:
        top_feats = {}

    # ---- base-rate-adjusted precision for the chosen operating points ----
    b = float(y_te.mean())
    adj = {}
    for label, t in [("f1", thr_f1["chosen_threshold"]), ("max_rec", float(max_rec_t))]:
        adj[label] = {f"q={q:.2f}": precision_at_base_rate(y_te, p_te_cal, t, q, b)
                      for q in (0.09, 0.02, 0.01)}
        for q in (0.09, 0.02, 0.01):
            prec_q = adj[label][f"q={q:.2f}"]
            print(f"  adjusted precision @{label}(t={t:.2f}) q={q:.2f}: {prec_q:.3f}")

    # ---- save ----
    MODELS_DIR.mkdir(exist_ok=True)
    with open(MODELS_DIR / "final_model.pkl", "wb") as fh:
        pickle.dump({"model": model, "name": best_model, "features": feats,
                     "calibration": cal_name,
                     "calibrator": fitted[cal_name][0] if cal_name != "raw" else None,
                     "threshold_f1": thr_f1["chosen_threshold"],
                     "threshold_recall0.7": tgt_t,
                     "threshold_max_recall": float(max_rec_t)}, fh)
    report = {
        "selected_model": best_model,
        "selection_basis": sel["protocol"],
        "selection_note": sel["selection_note"],
        "robust_summary": sel["summary"],
        "calibration": cal_name,
        "cal_brier_val_oos": oos_brier,
        "val_metrics_raw": vm_raw, "test_metrics_raw": tm_raw,
        "val_metrics": vm, "test_metrics": tm,
        "discrimination_note": "PR-AUC/ROC-AUC reported on raw scores "
                               "(rank-invariant; isotonic degenerates on the tiny val set); "
                               "Brier/operating points on calibrated probabilities",
        "test_at_f1_thr": thr_f1["test"],
        "test_at_recall0.7_thr": test_rec,
        "adjusted_precision_by_base_rate": adj,
        "calibration_test": cal,
        "top_features": top_feats,
    }
    (MODELS_DIR / "final_eval.json").write_text(json.dumps(report, indent=2))
    print(f"\nwrote {MODELS_DIR / 'final_model.pkl'} and final_eval.json")


if __name__ == "__main__":
    main()
