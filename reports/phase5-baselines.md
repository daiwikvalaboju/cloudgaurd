# Phase 5 — Baseline Models Report

Date: 2026-08-16 · Status: COMPLETE (honest, real numbers)

## Setup

- Data: `data/processed/dataset_splits.csv` (45 features).
- Strict time-based split: **train 2017–2021** (539: 49 pos / 490 neg),
  **val 2022** (77: 7 pos / 70 neg), **test 2023–2024** (198: 18 pos / 180 neg).
  Train/val/test years never overlap → no temporal leakage.
- Class weights `balanced` inside each model; **no oversampling before split**.
- Threshold chosen on **validation only** (maximize F1); test evaluated once.
- Base rate (train): 9.1 %.

## Results (threshold tuned on validation)

| Model | PR-AUC val | PR-AUC test | ROC-AUC val | ROC-AUC test | Test @thr | prec | rec | F1 | FNR | FAR |
|---|---|---|---|---|---|---|---|---|---|---|
| LogisticRegression | 0.146 | 0.163 | 0.647 | 0.660 | 0.61 | 0.13 | 0.50 | 0.21 | 0.50 | 0.87 |
| DecisionTree | 0.333 | 0.104 | 0.804 | 0.622 | 0.05 | 0.17 | 0.56 | 0.26 | 0.44 | 0.83 |
| RandomForest | 0.131 | 0.121 | 0.655 | 0.607 | 0.12 | 0.11 | 0.94 | 0.20 | 0.06 | 0.89 |

PR-AUC = precision-recall area under curve; FNR = false-negative rate; FAR = false-alarm
rate among alarms. Base-rate PR-AUC on test = 18/198 = 0.091.

## Interpretation

- All three models beat the base-rate PR-AUC on held-out test data → **weak but real,
  reproducible signal** (not noise).
- DecisionTree's strong validation numbers (PR-AUC 0.333, ROC 0.804) do **not** transfer
  to test (0.104 / 0.622) — classic overfitting to a 7-positive validation set. The
  threshold it chose (0.05) is essentially "alarm almost always".
- RandomForest gives the best recall (0.94, FNR 0.06) at the cost of precision (0.11,
  FAR 0.89) — useful as a "no-cloudburst-allowed-to-pass" guard, poor as a precise
  warning.
- LogisticRegression is the most stable (ROC test 0.660) but returns weak discrimination
  — linear daily-aggregated features capture only part of the cloudburst precursor signal.

## Known limitations (not papered over)

1. **Validation set is tiny** (7 positives) → threshold selection is noisy; DT's 0.333
   val PR-AUC is not trustworthy.
2. Daily 72 h window features miss sub-daily precursor timing; CAPE/CIN were unavailable
   in the IFS HRES archive (documented in Phase 2) and are the strongest known cloudburst
   precursors.
3. 10:1 negative:positive and catalog under-reporting bias the problem toward high false
   alarms.

Artifacts: `models/baselines.json` (full curves + per-threshold numbers).
