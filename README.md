# CloudGuard

Machine-learning cloudburst early-warning system for the Indian Himalayan Region (IHR).

Scientific-integrity-first: real verified event catalogs, real forecast-archive weather,
no fabricated events, no fabricated metrics, no data leakage. All phase reports carry
real numbers and state remaining problems honestly.

## Status

Phases 2–10 complete. See `reports/` for per-phase reports and `models/*.json` for
real evaluation artifacts.

## Data flow

1. **Events** (`data/events/master_events.csv`, 146 unique events 1970–2024):
   merged from Pareta & Pareta (2025, Natural Hazards) Table 1 (116) and
   Khanduri (2020) Table 2 (50). Merge decisions documented in
   `docs/event-merge-notes.md`.
2. **Geocoding** (`data/events/event_locations.csv`): Nominatim (OSM), district
   verification; `coord_source` records confidence. All 74 training-window events geocoded.
3. **Weather** (`data/weather/ifs/*.parquet`): ECMWF IFS HRES 9km forecast archive
   via Open-Meteo historical-forecast API (`models=ecmwf_ifs`), 13 core variables,
   hourly IST, window [event-3d, event+1d], elevation-downscaled. Available from
   2017-01-01 → training set = events 2017+ (74). Pre-2017 events are out of IFS scope.
4. **Negatives** (`data/weather/ifs_neg/*.parquet`): same cell, monsoon days of the
   same year, excluding ±3 days around any known event (anti-contamination).
5. **Dataset** (`data/processed/dataset_raw.csv`): 814 rows (74 pos / 740 neg),
   45 features, 72h windows ending before the target day (no event-day leakage).
   Strict time-based split: train 2017–21 / val 2022 / test 2023–24 (10:1 everywhere).

## Model results (honest)

Selected model: **XGBoost** (walk-forward CV on train years, mean PR-AUC 0.207).
Held-out test 2023–24: **PR-AUC 0.163** (base rate 0.091), ROC-AUC 0.589, Brier 0.087.

- F1-max threshold: precision 0.12, recall 0.28 (FNR 0.72).
- Max-recall threshold (t=0.01): precision 0.11, recall 0.67 (FNR 0.33, FAR 0.89).
- Recall ≥ 0.70 is NOT achievable on validation (max 0.57).
- Probabilities are **relative risk scores**, not calibrated probabilities.
  At natural (much rarer) event rates, production precision would be well below 0.11.

## API + frontend

```bash
source .venv/bin/activate
uvicorn api.main:app --reload --port 8000
# http://localhost:8000  -> dashboard (no build step)
# GET /health
# GET /forecast?lat=30.64&lon=79.03&days=3
```

- Same model (`ecmwf_ifs`), same 13 variables, same IST 72h windows as training
  (parity verified in tests).
- Graceful degradation: if the weather service fails, returns
  `weather_available=false` with **no fabricated probabilities**.

## Tests

```bash
source .venv/bin/activate
python -m pytest tests -q     # 16 tests: merge, geocodes, negative leakage, splits,
                              # feature parity, API + graceful degradation
```

## Key scripts

| Script | Purpose |
|---|---|
| `src/events/merge_events.py` | Merge the two event catalogs (deterministic) |
| `src/events/remap_event_ids.py` | Re-key downstream artifacts after regeneration |
| `src/events/geocode.py`, `apply_overrides.py` | Geocode event locations |
| `src/weather/fetch_ifs.py` | Fetch IFS HRES archives + live forecast |
| `src/weather/fetch_negatives.py` | Select + fetch negative-sample windows |
| `src/data/build_dataset.py`, `split_data.py` | Features, dataset, time-splits |
| `src/models/final_eval.py` | Walk-forward CV, final model + thresholds |
| `api/` | FastAPI service + dashboard |

## Reproduce

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m src.events.merge_events        # 1. merge catalogs
python -m src.events.remap_event_ids     #    keep downstream keys consistent
python -m src.events.geocode             # 2. geocode (Nominatim, ~1 req/s)
python -m src.weather.fetch_ifs          # 3. weather windows (2017+ events)
python -m src.weather.fetch_negatives select && python -m src.weather.fetch_negatives fetch
python -m src.data.build_dataset         # 4. feature dataset
python -m src.data.split_data            # 5. time-based splits
python -m src.models.final_eval          # 6. walk-forward CV + final model
```

## Caveats / integrity notes

- IFS HRES archive starts 2017; pre-2017 events are excluded from ML training.
- CAPE/CIN/BLH/TCWV are NOT consistently present in the archive, so the feature set is
  the 13 variables present in both archive and live forecast (train/inference parity).
- Event catalogs under-report; absence from the catalog ≠ no cloudburst. Negatives are
  therefore NOT filtered by weather, to avoid biasing them dry.
- Threshold tuning happens on the validation split only; the test split stays unseen.
- Validation is tiny (7 positives) → thresholds are noisy; walk-forward CV is used for
  model selection and this is reported explicitly.
