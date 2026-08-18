# Phase 7 — Final Model Evaluation & Uncertainty Report

Date: 2026-08-16 · Status: COMPLETE (honest, real numbers)

## Model selection (time-aware, no test leakage)

Walk-forward CV on **train years only** (fit years ≤ y−1, evaluate year y, y = 2018…2021).
Model chosen by mean validation PR-AUC:

| Model | PR-AUC (mean, 4 folds) | ROC-AUC (mean) |
|---|---|---|
| **XGBoost** | **0.207** | 0.645 |
| CatBoost | 0.180 | 0.636 |
| LogisticRegression | 0.173 | 0.626 |
| RandomForest | 0.154 | 0.652 |
| LightGBM | 0.139 | 0.579 |

**Selected model: XGBoost** (scale_pos_weight=10, 400 trees, lr 0.05, depth 4), refit on full
train, thresholds from validation (2022), test evaluated once.

## Held-out test results (2023–2024, 18 pos / 180 neg)

- **PR-AUC = 0.163** · **ROC-AUC = 0.589** · **Brier = 0.087** (test base rate 0.091).
- **F1-max threshold (val, t=0.08):** precision 0.12, recall 0.28, FNR 0.72, FAR 0.88.
- **Max-recall threshold (val, t=0.01):** precision 0.11, recall 0.67, FNR 0.33, FAR 0.89.
- **Recall ≥ 0.70 is NOT achievable on the validation set** (max val recall = 0.57 at t=0.01).
  This is reported honestly: the model cannot retrieve 70% of validation cloudbursts even at
  its most permissive threshold.

## Calibration

Brier score 0.087 (reference: predict the base rate ⇒ 0.083). Reliability curve
(`reports/figures/calibration.png`) shows probabilities near the extreme low end; the
model rarely emits probability > 0.2. Probabilities should be read as **relative risk
scores, not calibrated probabilities of a cloudburst**.

## Feature importances (XGBoost)

![feature importance](figures/feature_importance.png)

Top features are moisture/instability proxies (relative-humidity 24 h stats, dew-point
depression, low-cloud cover, precip totals/intensity) — physically sensible. CAPE/CIN are
absent because they are unavailable in the IFS HRES archive (Phase 2 constraint).

## Operational interpretation — MUST NOT be overstated

1. Skill above the base-rate PR-AUC (0.091) is **real but weak** (0.163). The model is a
   **risk-scoring** tool, not a reliable binary alarm.
2. Precision at any useful recall is low (≈0.11). Because the test set was sampled at a
   10:1 negative:positive ratio (far more cloudburst-dense than reality), **production
   precision would be much lower than 0.11** at the natural event rate. Expect frequent
   false alarms; use a human-in-the-loop and a high decision threshold.
3. The tiny labeled-event set (74) and the daily-aggregation of a deterministic NWP
   archive fundamentally cap the achievable skill. Sub-daily features and convective
   indices (CAPE, CIN, LI) would be required to move beyond this — currently impossible
   with the IFS HRES archive (train/inference parity constraint).
4. Uncertainty is communicated via the PR-AUC (skill), Brier/reliability (calibration),
   and the walk-forward spread — not via confidence intervals on single points.

## Artifacts

- `models/final_model.pkl` — fitted XGBoost + feature list + thresholds.
- `models/final_eval.json` — full per-fold walk-forward numbers, test metrics, calibration
  points, top features.
- `reports/figures/calibration.png`, `reports/figures/feature_importance.png`.

## Known limitations

- Validation (7 positives) is small; F1-max and max-recall thresholds are noisy.
- No event occurred in HP/JK in 2023–24 test window with high frequency; test skill is
  dominated by Uttarakhand events.
- Model output should always be paired with the next-72 h IFS forecast; if the weather
  service is unavailable the system must degrade gracefully (Phase 8 requirement).
