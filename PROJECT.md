# CloudGuard — Project State

Cloudburst risk for India: location → ECMWF IFS HRES → features → XGBoost →
relative risk score.

**Do not** retrain, overwrite `models/final_model.pkl`, or edit
`api/predict.py` / `api/weather_client.py`.

## Done

- **Frontend** — 5 pages share `js/atmosphere.js`: one fixed rain layer, falling
  downward, behind content, to the footer. Browser-verified. Full state names
  via `api/states.py` (never `UK`/`JK`). Scores render `N / 100`, never `%` —
  not probabilities.
- **Numbers** — `api/facts.py` derives every displayed figure from disk. The
  deployed model predates the dataset (814 samples; test 198/18; PR-AUC
  0.163); the site discloses this.
- **Data repair** — recovered provenance for 23 events from Pareta & Pareta
  (2025) Table 1 in `data/raw/pareta_events_raw.md`. Fixed 4 year errors
  (CB0074 was the 2013 Kedarnath disaster labelled 2017), merged CB0046 →
  CB0147, fixed Ladakh coordinates, refetched that weather.

## State

166 verified + 26 unconfirmed events. Train 560 (51 pos), val 99 (9), test 220
(20). **95 tests pass.**

## Status: NOT READY FOR TRAINING

1. 22 of 51 training positives rest on a bare catalog row; val/test 0% bare.
2. No positive has a rainfall measurement (0/91).
3. 89/91 positives Himalayan — no nationwide validation data.

Audit: `python -m src.data.audit_catalog` → `reports/india_dataset_quality.md`
