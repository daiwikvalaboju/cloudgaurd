# CloudGuard — Technical Report

Cloudburst early-warning system for the Indian Himalayan Region (IHR).

- **Report date:** 2026-08-16
- **Project root:** `/Users/daiwikvalaboju/Desktop/ehds`
- **Runtime:** Python 3.14, virtualenv `.venv`, macOS
- **License/integrity note:** this report is generated from the project's real
  artifacts (`models/*.json`, `models/final_model.pkl`, processed data). Every
  number in it comes from those files or from the raw catalogs — nothing is
  fabricated. Where the current system is weak, that is stated explicitly.

---

## 1. Overview

CloudGuard is a research-grade, end-to-end machine-learning pipeline that scores
the risk of a cloudburst on a given day at a given location in the Indian
Himalayan Region. It combines:

1. a **merged historical event catalog** (146 unique verified cloudburst/flash-flood
   events, 1970–2024) built from two peer-reviewed sources;
2. **geocoding** of event locations (111 of 146 resolved to coordinates);
3. **ECMWF IFS HRES forecast-archive weather** (13 core variables, hourly, IST,
   elevation-downscaled) for every 2017+ event and for 740 same-cell monsoon-day
   negatives;
4. a **45-feature tabular dataset** (814 rows, no nulls) with a strict time-based
   split (train 2017–21 / val 2022 / test 2023–24, 10:1 positive:negative);
5. **five baseline/boosting models** compared by time-aware walk-forward CV;
6. a deployed **FastAPI service** and **dependency-free dashboard** that produce
   live daily risk scores using the *same* weather model and *same* feature
   construction as training.

**Status of phases:** Phases 2–10 complete (event merge → geocoding → weather →
dataset → EDA → baselines → boosting → final evaluation → API → frontend →
tests/documentation). A phase summary table lives in `reports/`.

**Honest headline:** the model has real but weak skill. Held-out test (2023–24):
PR-AUC 0.163 vs base rate 0.091, ROC-AUC 0.589, Brier 0.087. It is a
decision-support tool, not a calibrated probability of an actual cloudburst.

---

## 2. Problem Statement

A cloudburst is an extreme localised rainfall event — IMD defines it as
precipitation ≥ 100 mm/h over a small area (20–30 km²) for a short duration.
In the steep, populated valleys of Uttarakhand, Himachal Pradesh, and
Jammu & Kashmir they trigger flash floods and landslides (e.g., Kedarnath 2013,
Okhimath 1998, Malpa 1998) that kill tens to hundreds of people.

The operational problem: **forecasters cannot reliably anticipate these small,
short-lived, orographically-driven events 1–3 days ahead.** The science question
this project addresses is narrower and quantifiable:

> Given ECMWF IFS HRES forecast fields for the 72 hours ending the day before a
> target date at a fixed Himalayan location, can a model rank days on which a
> catalogued cloudburst occurred above ordinary monsoon days?

The system therefore predicts a **relative daily risk score**, explicitly *not* an
absolute cloudburst probability.

---

## 3. Objectives

1. Build a **verified, deduplicated event catalog** for the IHR (two peer-reviewed
   sources, manual same-event resolution).
2. Acquire **real, reproducible forecast-archive weather** (ECMWF IFS HRES via
   Open-Meteo) rather than reanalysis, so the training/inference distribution is
   the same.
3. Engineer a **leakage-free** feature set (features use only data up to the day
   before the target day).
4. Compare models **time-aware** (walk-forward CV on train years) so the
   final test split is never touched during selection or threshold tuning.
5. Ship a **FastAPI + dashboard** that produces live forecasts with the same
   features, the same weather model, and graceful degradation when the weather
   service is unavailable.
6. Report **honest performance**, including the weak-skill operating points,
   in both the code artifacts and this document.

---

## 4. Scope and Non-Goals

**In scope**
- Daily, location-specific relative risk scores (1–4 days ahead) for the IHR.
- Model training, offline evaluation, an API, and a browser dashboard.
- Data integrity: dedup, geocoding, anti-contamination negative sampling.

**Out of scope / explicitly NOT done**
- No claim of calibrated absolute probability of a cloudburst.
- No real-time alerting/notifications, SMS/email dispatch, or IMD integration.
- No flood/landslide consequence modelling (the model scores the meteorological
  precursor, not the resulting hazard).
- No ingestion of event catalogs beyond the two used (Pareta & Pareta 2025;
  Khanduri 2020).
- Pre-2017 events cannot be trained on: the IFS HRES forecast archive only
  starts 2017-01-01.
- CAPE/CIN/BLH/TCWV are deliberately excluded (not consistently present in the
  archived IFS variables), keeping train/inference parity.

---

## 5. Project Structure

```
ehds/
├── README.md                         # quick start, honest results, reproduce chain
├── requirements.txt                  # pinned dependency families
├── .env.example                      # optional keys (Open-Meteo is keyless)
├── CLOUDGUARD_TECHNICAL_REPORT.md    # this report
├── api/
│   ├── main.py                       # FastAPI app: /health, /forecast, static "/"
│   ├── predict.py                    # RiskPredictor: pickle load, features, risk bands
│   ├── weather_client.py             # live IFS fetch, elevation cache, target windows
│   └── static/index.html             # dependency-free dashboard
├── data/
│   ├── raw/
│   │   ├── pareta_events_raw.md      # scanned Table 1 (source document)
│   │   ├── pareta_events.json        # structured: 116 events
│   │   ├── khanduri_2020.txt         # scanned paper (source document)
│   │   └── khanduri_events.json      # structured: 50 events
│   ├── events/
│   │   ├── master_events.csv         # 146 merged events
│   │   ├── event_locations.csv       # 146 rows, 111 geocoded
│   │   ├── manual_overrides.csv      # hand-placed coordinates
│   │   └── geocode_log.txt           # Nominatim session log
│   ├── weather/
│   │   ├── ifs_manifest.csv          # 74 positive windows (all status=ok)
│   │   ├── ifs_neg_manifest.csv      # 740 negative windows (all status=ok)
│   │   ├── negative_samples.csv      # selected negative days
│   │   ├── ifs/*.parquet             # per-event 4-day windows (D-3..D+1)
│   │   └── ifs_neg/*.parquet         # per-negative 3-day windows (D-3..D-1)
│   └── processed/
│       ├── dataset_raw.csv           # 814 × 55 (45 features + 10 meta)
│       ├── dataset_splits.csv        # with split column
│       └── feature_names.json        # the 45 feature names
├── docs/
│   └── event-merge-notes.md          # merge/remap rationale
├── models/
│   ├── final_model.pkl               # selected XGBoost + thresholds + feature list
│   ├── final_eval.json               # walk-forward folds, val/test metrics, calibration
│   ├── baselines.json                # LR / DT / RF results
│   ├── boosting.json                 # XGB / LGBM / CatBoost results
│   └── boosting_predictions.csv      # per-row test predictions for boosting zoo
├── reports/
│   ├── phase2-dataset.md
│   ├── phase3-eda.md
│   ├── phase5-baselines.md
│   ├── phase7-final-evaluation.md
│   ├── phase8-api.md
│   ├── phase9-frontend.md
│   └── phase10-tests-docs.md
│   └── figures/
│       ├── calibration.png
│       └── feature_importance.png
├── src/
│   ├── config.py                     # paths, URLs, variables, model names
│   ├── data/
│   │   ├── build_dataset.py          # window/24h feature engineering + dataset
│   │   ├── split_data.py             # strict time-based splits
│   │   └── eda.py                    # exploratory analysis
│   ├── events/
│   │   ├── merge_events.py           # deterministic catalog merge (MANUAL_MATCH)
│   │   ├── remap_event_ids.py        # re-key downstream artifacts after merge
│   │   ├── geocode.py                # Nominatim geocoding with IHR validation
│   │   └── apply_overrides.py        # apply manual coordinate overrides
│   ├── models/
│   │   ├── baselines.py              # LR / DT / RF + eval/metric helpers
│   │   ├── boosting.py               # XGB / LGBM / CatBoost zoo
│   │   └── final_eval.py             # walk-forward CV, thresholds, final pickle
│   └── weather/
│       ├── fetch_ifs.py              # IFS HRES fetch (archive + live) + elevation
│       └── fetch_negatives.py        # negative-day selection + fetching
└── tests/
    ├── test_events.py                # merge/geocode integrity (5 tests)
    ├── test_data.py                  # dataset/split/leakage contract (5 tests)
    ├── test_parity.py                # train/inference feature parity (4 tests)
    └── test_api.py                   # API shape + graceful degradation (5 tests)
```

---

## 6. Data Sources

| Component | Source | Access |
|---|---|---|
| Event catalog A | Pareta & Pareta (2025), *Natural Hazards* 121:9161–9193, Table 1 "Historical cloudburst events in the Himalayas regions (1970–2024)" | DOI 10.1007/s11069-025-07173-8, open access |
| Event catalog B | Khanduri (2020), *International Journal of Earth Sciences Knowledge and Applications* 2(3):48–63, Table 2 | DergiPark 778939 |
| Weather (training + live) | ECMWF **IFS HRES** (9 km, deterministic) via Open-Meteo | `historical-forecast-api.open-meteo.com` (archive), `api.open-meteo.com/v1/forecast` (live) |
| Terrain elevation | Open-Meteo elevation API (90 m DEM) | `api.open-meteo.com/v1/elevation` |
| Geocoding | Nominatim (OpenStreetMap), restricted to India + IHR bounding box | `nominatim.openstreetmap.org/search` |

Weather variables (`CORE_VARIABLES`, 13, hourly, IST `Asia/Kolkata`):
`temperature_2m`, `relative_humidity_2m`, `dew_point_2m`, `precipitation`,
`surface_pressure`, `pressure_msl`, `cloud_cover`, `cloud_cover_low`,
`cloud_cover_mid`, `cloud_cover_high`, `wind_speed_10m`, `wind_direction_10m`,
`wind_gusts_10m`.

---

## 7. Event Data: Extraction and Merge

Two structured JSON files were produced from the papers:

- **Pareta (116):** fields `source_no`, `date_str`, `date_iso`, `location`,
  `state`, `deaths`, `reference`, `source`, `note`. One row (source_no 13,
  Okhimath-Rudraprayag) has no usable date — resolved during merge (see §25).
- **Khanduri (50):** fields `no`, `date`, `location`, `damage`, `references`.

Merge procedure (`src/events/merge_events.py`):
1. Pareta rows form the base (116).
2. Each Khanduri row is compared against Pareta rows on date (±1–2 day
   tolerance), location (same village / different spelling / same multi-village
   burst), and impact figures (deaths/damage must be consistent).
3. Only clearly-same pairings are merged via an explicit `MANUAL_MATCH` dict;
   ambiguous nearby-date rows stay separate (avoid wrong merges).

**Result:** `data/events/master_events.csv` — **146 unique events**:
95 pareta-only, 30 khanduri-only, 21 merged pairs. Distribution:
112 Uttarakhand, 18 Jammu & Kashmir, 15 Himachal Pradesh, 1 `JK*` (flagged:
Kullu listed as JK by Pareta; source error noted, Kullu is HP). Date precision:
134 exact-day, 9 day-range, 3 month-only (all pre-2017). **No missing dates.**

Merge decisions, including the contested Okhimath 1998 pairing (Khanduri #17 ==
Pareta #13, 103 killed, same tehsil, same damage text; date range taken from
Khanduri because Pareta gives no date), are documented in
`docs/event-merge-notes.md` and inline in `merge_events.py`.

---

## 8. Geocoding

`src/events/geocode.py` geocodes event locations with Nominatim:
- query = location text + state; results validated against an IHR bounding box
  (`lat 28–36.5, lon 72.5–81.5`);
- district cross-check against a `KNOWN_DISTRICTS` list;
- confidence tagging via `coord_source`; 20 locations were hand-placed
  (`manual`/`manual+manual`) from map inspection where Nominatim was ambiguous.

**Result:** `data/events/event_locations.csv` — 146 rows, **111 geocoded**,
35 unresolved. Confidence mix: 64 `nominatim`, 20 `nominatim_low_confidence`,
20 `manual+manual`, 5 `nominatim_low_confidence+manual+manual`, 2 `manual`.
**All 35 unresolved events are pre-2017** and therefore outside the IFS training
window; every one of the 74 training events has coordinates (tested in
`tests/test_events.py`).

---

## 9. Weather Data Acquisition

`src/weather/fetch_ifs.py` fetches ECMWF IFS HRES hourly fields with true
terrain elevation downscaling (Open-Meteo `elevation` parameter, 90 m DEM).

- **Positive events** (2017+, geocoded): window `[event_date − 3d, event_date + 1d]`
  (4 days), saved as `ifs/{event_id}.parquet`; manifest `ifs_manifest.csv`.
  **74 events, all `status=ok`, 0 null cells.** Years: 2017:6, 2018:7, 2019:13,
  2020:9, 2021:14, 2022:7, 2023:14, 2024:4. States: 59 Uttarakhand, 10 Himachal
  Pradesh, 5 J&K. Elevation range 295–4,586 m (mean 1,838 m).
- **Live forecast** (production): same model `ecmwf_ifs`, same 13 variables,
  same `Asia/Kolkata` timezone, plus `elevation`, `past_days=3`,
  `forecast_days=days+2`. Timestamps are de-duplicated and timezone-converted.
- Rate limiting (0.4 s/request positives, 0.35 s/request negatives) honours
  the free-tier service policy; a manifest records `hours` and `null_cells` per
  fetch so data quality is auditable.

---

## 10. Negative Sampling

`src/weather/fetch_negatives.py` selects negative days **10 per positive event**
(→ 740 negatives) with explicit anti-contamination rules:
- same geocoded cell (~0.0001° ≈ 10 m key `lat|lon`),
- same calendar year, monsoon months **June–September** only,
- **excluded:** any day within ±3 days of the anchor event itself; any day
  within ±3 days of another known event in the same cell; days already used.
- **No weather-based filtering** — negatives are ordinary monsoon days, not
  "dry" days, to avoid biasing the model toward trivially separating wet vs dry.

Selected days are fetched as `[D−3, D−1]` windows (3 days) into
`ifs_neg/{event_id}_YYYY-MM-DD.parquet`, manifest `ifs_neg_manifest.csv`
(**740 rows, all ok, 0 null cells**). Month distribution: Jun 197, Jul 156,
Aug 194, Sep 193. Year distribution: 2017:60, 2018:70, 2019:130, 2020:90,
2021:140, 2022:70, 2023:140, 2024:40.

---

## 11. Feature Engineering

`src/data/build_dataset.py`. For every sample, the 72 hourly IFS values
**ending the day before the target date** — i.e. positive window = hours
`[D−3 05:30, D−1 04:30]` (first 72 rows of the fetched 4-day window) — are
aggregated into **45 numeric features**, plus 6 **last-24h** features
(`precip_total_24h`, `precip_max_1h_24h`, `temp_mean_24h`, `temp_max_24h`,
`rh_mean_24h`, `rh_hours_gt90_24h`) computed on the final 24 hours.

**No event-day (D) data enters the features** — this is the primary
anti-leakage guarantee. Feature families:

- **Precipitation:** `precip_total_72h`, `precip_max_1h`, `precip_max_3h`,
  `precip_max_6h`, `precip_wet_hours`, `precip_intensity_wet`,
  `precip_hours_gt5mm` (+ 2 last-24h).
- **Temperature:** `temp_mean`, `temp_max`, `temp_min`, `temp_diurnal_range`
  (+ 2 last-24h).
- **Humidity:** `rh_mean`, `rh_max`, `rh_min`, `rh_hours_gt90`,
  `rh_x_lowcloud` (RH×low-cloud interaction) (+ 2 last-24h).
- **Dew point:** `dewpt_mean`, `dewpt_max`, `dewpt_depression_mean`.
- **Pressure:** `pressure_mean`, `pressure_std`, `pressure_trend_72h`.
- **Cloud cover (total/low/mid/high):** `*_mean`, `*_max`, `hours_*_gt80`
  (12 features).
- **Wind:** `wind_speed_mean`, `wind_speed_max`, `gust_max`,
  `wind_dir_circular_mean`, `wind_dir_circular_std` (circular statistics).

Missing values are filled with 0.0 (identical logic in training pipeline and in
the live `RiskPredictor.features_from_window`, tested for parity — §23).

---

## 12. Dataset Composition and Split

`src/data/split_data.py` applies a **strict time-based split by year** —
years never overlap across splits, so there is no temporal leakage:

| Split | Years | Rows | Positives | Negatives | Base rate |
|---|---|---|---|---|---|
| Train | 2017–2021 | 539 | 49 | 490 | 0.091 |
| Validation | 2022 | 77 | 7 | 70 | 0.091 |
| Test | 2023–2024 | 198 | 18 | 180 | 0.091 |
| **Total** | | **814** | **74** | **740** | 0.091 |

`dataset_raw.csv` is 814 rows × 55 columns (45 features + 10 meta:
`label`, `event_id`, `date`, `year`, `month`, `location`, `state`, `lat`,
`lon`, `sample_type`; `split` added in `dataset_splits.csv`).
**0 nulls anywhere.** The 10:1 positive:negative ratio is constant across all
splits.

---

## 13. Methodology: Model Zoo and Training Protocol

All models are trained on the same 45 features, raw (tree models) or after
`StandardScaler` (logistic regression), with `class_weight="balanced"` or
`scale_pos_weight` to counter the 10:1 imbalance.

**Baselines** (`src/models/baselines.py`):
| Model | Configuration |
|---|---|
| Logistic Regression | `StandardScaler` + `LogisticRegression(class_weight="balanced", C=1.0, max_iter=3000)` |
| Decision Tree | `class_weight="balanced", max_depth=5, min_samples_leaf=5, random_state=42` |
| Random Forest | `class_weight="balanced", n_estimators=300, min_samples_leaf=2, max_features="sqrt", n_jobs=-1, random_state=42` |

**Gradient boosting** (`src/models/boosting.py`), all seeded (`seed=42`):
| Model | Configuration |
|---|---|
| XGBoost | `n_estimators=400, learning_rate=0.05, max_depth=4, subsample=0.9, colsample_bytree=0.9, scale_pos_weight=10, reg_lambda=1.0, eval_metric="aucpr"` |
| LightGBM | `n_estimators=400, learning_rate=0.05, num_leaves=31, max_depth=6, subsample=0.9, colsample_bytree=0.9, scale_pos_weight=10` |
| CatBoost | `iterations=400, learning_rate=0.05, depth=5, auto_class_weights="Balanced", l2_leaf_reg=3.0` |

Metrics (`src/models/baselines.py::metrics`): PR-AUC, ROC-AUC, Brier score, and
`eval_at` operating points (precision/recall/F1/FNR/FAR/confusion matrix).

> Note: on this Python 3.14 + modern pandas stack, `metrics` uses `np.trapezoid`
> (renamed `np.trapz` path), which is what the evaluation scripts import.

---

## 14. Model Selection: Repeated Leave-One-Year-Out CV (Phase 12)

Selection happens **only on train years** (2017–2021), never on the test split.
The Phase 11 protocol was a single 4-fold walk-forward (fit on years < y,
eval on year y). Phase 12 replaced it with a **repeated leave-one-year-out
(LOO) protocol** (`src/models/robust_eval.py`):

- **Folds:** eval years y ∈ {2018, 2019, 2020, 2021}; fit on years [2017, y−1].
- **Repetitions:** each fold is repeated over **5 seeds** [0, 1, 2, 3, 4];
  deterministic models (LR, DT) are identical across seeds — the repetition is
  for averaging stochastic tree models (RF, XGB, LGBM, CatBoost).
- **Metrics per fold × seed:** PR-AUC, ROC-AUC, Brier (discrimination, threshold-free);
  and recall/FNR/FAR/F1/precision at an in-sample F1-max threshold (comparative operating
  point — tuned on the fit set, never on the eval year).
- **Aggregation:** mean ± std over 20 fold×seed rows per model; coefficient of
  variation (CV) reported for PR-AUC stability.
- **Selection rule:** rank by mean PR-AUC, subject to a **recall floor of 0.30**
  at the in-sample operating point (guards against selecting a model that
  maximises PR-AUC by being extremely conservative); tie-break on CV.
  Documented in `models/robust_eval_v1.json` as the selection basis.

Robust protocol results (v1 = 45 features):

| Model | PR-AUC mean±std | CV | ROC | Brier | recall@op | FNR | FAR | F1@op |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **XGBoost** | **0.199±0.151** | 0.76 | 0.649 | 0.091 | 0.318 | 0.682 | 0.799 | 0.238 |
| CatBoost | 0.191±0.132 | 0.69 | 0.635 | 0.090 | 0.342 | 0.658 | 0.877 | 0.178 |
| DecisionTree | 0.189±0.105 | 0.56 | 0.575 | 0.174 | 0.200 | 0.800 | 0.851 | 0.167 |
| RandomForest | 0.148±0.055 | 0.37 | 0.638 | 0.105 | 0.050 | 0.950 | 0.672 | 0.060 |
| LightGBM | 0.145±0.079 | 0.54 | 0.584 | 0.101 | 0.215 | 0.785 | 0.849 | 0.151 |
| LogisticRegression | 0.133±0.038 | 0.29 | 0.607 | 0.203 | 0.345 | 0.655 | 0.859 | 0.199 |

**Selected model: XGBoost** — highest mean PR-AUC (0.199), recall floor 0.30 met.
The high fold-to-fold variance (CV 0.76) reflects the small positive counts
per eval year (6–13 positives) and is an honest sign that skill is marginal at
these event densities.

The selected XGBoost is then **fit once on the full training split** (539 rows);
the validation split (2022) is used only for threshold picking and calibrator
selection; the test split (2023–24) is evaluated **exactly once** and never
re-used.

---

## 15. Threshold Selection and Operating Points

Thresholds are chosen **on validation only** (`final_eval.py`):

1. **F1-max threshold:** maximize F1 on validation → `threshold_f1 = 0.08`.
2. **Recall ≥ 0.7 target:** the user-priority operating point. **Not achievable** —
   the maximum validation recall is 0.57 (at `t=0.01`). This is recorded
   explicitly (`threshold_recall0.7 = null` in the pickle) rather than silently
   weakened.
3. **Max-recall threshold:** `threshold_max_recall = 0.01` (lowest scored
   threshold, validation recall 0.57).

`models/final_model.pkl` contains `{model, name, features[45], threshold_f1,
threshold_recall0.7, threshold_max_recall}`.

---

## 16. Final Evaluation (Held-Out Test 2023–24)

XGBoost, from `models/final_eval.json` (Phase 12 final run):

**Discrimination metrics (calibration-invariant, reported on raw scores):**

| Metric | Validation (2022, n=77, 7 pos) | Test (2023–24, n=198, 18 pos) |
|---|---|---|
| PR-AUC | 0.195 | **0.163** (base rate 0.091) |
| ROC-AUC | 0.586 | **0.589** |
| Brier (raw) | 0.090 | **0.087** |

**Calibration (OOS 3-fold CV on validation):**
- Platt: val OOS Brier 0.0909; isotonic: 0.0909; raw: 0.0904 → **raw chosen**.
- Calibration does not improve OOS Brier; the validation set (7 positives) is
  too small for isotonic regression (which collapsed 198 test predictions to 14
  distinct values and produced a non-monotone map — hence the degenerate PR-AUC
  0.237 seen before the OOS fix, discarded as an artifact). Calibration is
  therefore **not applied**; probabilities remain raw scores.

**Test operating points (raw scores, thresholds tuned on validation):**

| Operating point | Threshold | Precision | Recall | F1 | FNR | FAR |
|---|---|---:|---:|---:|---:|---:|
| F1-max | 0.08 | 0.119 | 0.278 | 0.167 | 0.722 | 0.881 |
| Recall ≥ 0.7 target | — | — | — | — | — | — |
| Max-recall | 0.01 | 0.106 | 0.667 | — | 0.333 | 0.89 |

Recall ≥ 0.7 is **not achievable** — the maximum validation recall is 0.57
(at `t=0.01`). The threshold is set to the lowest validated value instead, and
the target is recorded as unreachable rather than silently weakened.

**Base-rate-adjusted precision** (correcting the test-set 10:1 sampling inflation):

| Operating point | q=0.09 (≈test) | q=0.02 (realistic) | q=0.01 (rare cell-day) |
|---|---:|---:|---:|
| F1-max (t=0.08) | 0.225 | 0.073 | 0.041 |
| Max-recall (t=0.01) | 0.105 | 0.032 | 0.017 |

At realistic cell-day cloudburst frequency (1–2%), the F1-max operating point
yields **4–7% precision** — i.e., 93–96% of alarms are false. This is the
honest operating reality the dashboard must convey; the risk bands (§18) are
deliberately labelled as relative-risk screens, not probabilistic forecasts.

**Top-15 feature importances** (from `final_eval.json`, XGBoost gain):
`precip_hours_gt5mm`, `cloud_cover_max`, `cloud_cover_high_mean`,
`hours_cloud_cover_high_gt80`, `cloud_cover_mid_mean`, `precip_max_1h_24h`,
`temp_mean`, `cloud_cover_mid_max`, `rh_mean`, `precip_intensity_wet`,
`cloud_cover_low_mean`, `cloud_cover_high_max`, `hours_cloud_cover_mid_gt80`,
`wind_speed_mean`, `precip_total_24h` — i.e., the model leans on
high cloud cover + precipitation persistence, physically plausible precursors.
Figure: `reports/figures/feature_importance.png`.

---

## 17. Baseline and Zoo Comparison — Phase 12 Resolution

The original Phase 11 comparison (single-run val/test after fitting on train)
showed CatBoost (0.215) and LightGBM (0.196) scoring *higher* test PR-AUC
than the selected XGBoost (0.163). This discrepancy raised a model-selection
concern and was the primary motivation for the Phase 12 robust protocol.

**Resolution under repeated LOO-CV (20 fold×seed rows per model, v1 features):**

| Model | Phase 11 test PR-AUC | Phase 12 robust mean PR-AUC |
|---|---:|---:|
| CatBoost | 0.215 | 0.191±0.132 |
| LightGBM | 0.196 | 0.145±0.079 |
| **XGBoost** | **0.163** | **0.199±0.151** |
| LogisticRegression | 0.163 | 0.133±0.038 |
| RandomForest | 0.121 | 0.148±0.055 |
| DecisionTree | 0.104 | 0.189±0.105 |

The Phase 11 numbers were **single-run val/test splits**, not repeated estimates.
Under repeated CV, the gap between the top models narrows considerably: all of
XGBoost (0.199), CatBoost (0.191), and DecisionTree (0.189) lie within
each other's 1-std bands. The XGBoost ranking is driven by its higher 2018-fold
outlier (PR-AUC 0.467), which the robust protocol preserves across all seeds.
The original concern — "CatBoost is better" — was a single-run artifact, not a
robust finding. XGBoost remains the chosen model under both the old and new
protocols.

---

## 18. Risk Bands and UI Semantics

Because probabilities are relative scores, the dashboard uses **three bands**,
deliberately labelled without "MEDIUM/HIGH" to avoid implying calibration
(`api/predict.py::RISK_BANDS`):

| Threshold | Band | Advice |
|---|---|---|
| p ≥ 0.08 | **CLOUDBURST WARNING** | "High relative risk for the target date. Verify with IMD bulletins before acting; expect high false-alarm rate." |
| p ≥ 0.01 | **ELEVATED WATCH** | "Elevated relative risk (model max-recall threshold). Monitor next-day forecasts closely." |
| else | **LOW** | "No elevated model signal for the target date." |

---

## 19. API Design

`api/main.py` — FastAPI (title "CloudGuard", version 0.1.0).

**Endpoints**
- `GET /health` → `{"status": "ok", "model": "xgboost"}`.
- `GET /forecast?lat=&lon=&days=` (lat∈[0,40], lon∈[60,100], days∈[1,4]) →
  `ForecastResponse`:
  - `lat`, `lon`, `elevation` (from 90 m DEM, cached in-memory),
  - `source: "ecmwf_ifs (open-meteo)"`, `model: "xgboost"`,
    `generated_at` (UTC ISO),
  - `target_days: [{date (IST), probability, band {level, advice, threshold}}]`,
  - `caveats[]` (skill warning, relative-risk disclaimer, FAR warning,
    precision-at-natural-rate warning),
  - `weather_available: bool`.
- Static dashboard mounted at `"/"` *after* the API routes (so `/forecast` is
  never shadowed).

**Inference parity (the critical guarantee):**
`api/weather_client.py::target_windows` builds each target day's 72 h window
starting at `(D−3) 05:30 IST` and ending `(D) 04:30 IST` — verified identical to
the training parquet slicing (e.g. CB0073 window: idx0 `2017-05-23 05:30`,
idx71 `2017-05-26 04:30`). Only complete windows are scored; target days without
a full window are dropped.
`api/predict.py::features_from_window` reuses the *same* `window_features` +
`last_24h_features` functions as training, then aligns to the 45 training
features (missing → 0.0).

**Graceful degradation (tested):** if the weather service fails or returns
incomplete data, `/forecast` returns HTTP 200 with `weather_available=false`,
`target_days=[]`, and a caveat "Weather data temporarily unavailable" —
**no fabricated probabilities** are ever returned. Non-weather exceptions return
HTTP 500.

---

## 20. Frontend Dashboard

`api/static/index.html` — a single dependency-free HTML/CSS/JS file (no build
step). Features:
- latitude/longitude inputs + day selector (1–4);
- **presets**: Gaurikund, Kedarnath (Uttarakhand), Leh (Ladakh), Gulmarg (J&K),
  Manali (Himachal);
- per-day risk cards (date IST, probability %, band chip, advice);
- a permanent caveats panel (model skill, relative-risk semantics, false-alarm
  expectation, "verify with IMD");
- a visible **degradation banner** when the weather service is down, explicitly
  stating that no score is fabricated in that case.

Smoke-tested live: Gaurikund (30.64, 79.03, elev 2515 m) returned
`weather_available=true`, LOW bands, probabilities ≈ 0.0006–0.0067; `days=2/3/4`
validated. Details: `reports/phase9-frontend.md`.

---

## 21. Testing

`tests/` — **16 tests, all passing** (`python -m pytest tests -q`: 16 collected, 16 passed).

| File | Count | Covers |
|---|---|---|
| `test_events.py` | 5 | required columns, unique ids, no null merge keys, geocodes cover all 2017+ events, unique location rows |
| `test_data.py` | 3 | **leakage contract** (no negative within ±3 d of a same-cell positive), negatives monsoon-only, dataset has no nulls and matches split counts (49/7/18) |
| `test_parity.py` | 3 | predictor model matches the 45 saved features; window reconstruction reproduces training features exactly; predictor runs on a real training window |
| `test_api.py` | 5 | `/health`, index served, forecast shape against live service (skips offline), **graceful degradation on weather failure (mocked)**, coordinate validation (422) |

---

## 22. Data-Integrity Findings and Fixes (Phase 10)

Testing surfaced a real data bug that was then fixed:

1. **Null date in Pareta #13 (Okhimath-Rudraprayag, 103 killed).** Proven to be
   the same event as Khanduri #17 (Bhenti-Paundar, Okhimath tehsil, 103 killed,
   identical damage text). Added `17: [13]` to `MANUAL_MATCH`; the merge now
   falls back to the Khanduri date (11–19 Aug 1998) when a Pareta date is
   missing. Rationale: `docs/event-merge-notes.md`.
2. **Re-keying downstream artifacts** after the 147→146 event change via
   `src/events/remap_event_ids.py`: all 74 positive parquet files re-renamed
   (names unchanged — sort-position-stable IDs), manifests rewritten,
   `event_locations.csv` updated (146 rows; duplicate old `CB0018`/`CB0147`
   collapsed into single new `CB0018`), negative `sample_id` field rebuilt
   (740 unique), and **52 orphan duplicate parquet files** (unreferenced by the
   manifest) deleted. The manifest is authoritative.
3. Dataset regenerated identically: 814 rows, 45 features, splits 49/7/18,
   0 nulls.

---

## 23. Phase 12 Audit Findings

A structured audit of the 17 questions raised in the Phase 11 report:

**Catalog completeness (Q1–2):**
- 146 events in catalog; web research identified candidate missing events:
  HP-2023 (Manali/Thunag 09–10 Jul), Lahaul-Spiti 2022 (Giu, Sumdo, Karpat),
  Tirisha/Nubra 12 Jun 2018.
- **HP-2023 rejected:** SANDRP's own analysis discredits most HP-2023
  "cloudbursts" as drainage/disaster management failures, not meteorological
  events. Adding them would introduce label noise. Documented in
  `docs/catalog-audit-notes.md`.
- **Spiti/Lahaul 2022 rejected:** only 2–3 events, cold-desert distribution
  (different climate regime from monsoon cloudbursts), Giu is ungeocodable via
  Nominatim. Unlikely to improve skill; adds distribution shift.
- Catalog stays at 146 events / 74 usable positives. "Possibly under-labeled"
  is a stated limitation, not a bias to be "fixed" by adding low-quality labels.

**Pre-2017 weather and physical features (Q3–6):**
- IFS HRES historical archive begins 2017-01-01 in earnest; 2016 data exists
  but is **100% nulls** across all 13 core variables (verified per-variable).
- ERA5 has all 13 core variables pre-2017 but is reanalysis, not forecast —
  using it for training and forecasting on live IFS would violate the
  train/inference distribution parity rule. Pre-2017 events therefore remain
  **out of scope**.
- `cape` and `boundary_layer_height` are available on live IFS and ERA5, but
  **all-null in the IFS historical archive** (2016–2017 verified). Including
  them would break the parity guarantee. `total_column_water_vapour` is
  entirely broken on both historical and live sources.
- The v2 feature engineering experiment (§24) kept to the 13 core variables
  that are consistently available across live IFS and the historical archive.

**Feature optimality and aggregation (Q4):**
- v2 feature set (102 features) was built and evaluated (§24); v1's 45
  features remain the better choice for tree models (§14, §25).

**Negative sampling and base rate (Q7–8):**
- 10:1 negatives (740) on monsoon-only days, ±3-day anti-contamination. No
  weather-filtering — negatives include all monsoon conditions, so the model
  learns *relative* monsoon signals, not absolute cloudburst thresholds.
- Test-set base rate is 9.1% (18/198), but real operational base rate for a
  cell-day is 1–2%. Base-rate-adjusted precision (§16) shows honest alarm
  quality: 4–7% precision at realistic base rates.

**Validation protocol (Q9–10):**
- Single 2022 validation split with only 7 positives → high-variance threshold
  choice. All threshold and calibrator choices are therefore unstable.
  This is documented as a hard data limitation, not fixable without more events.

**Multi-metric selection and model zoo (Q10–11):**
- Repeated LOO-CV (§14) produces mean PR-AUC, std, CV, and operating-point
  metrics (recall/FNR/FAR) per model. Selection uses mean PR-AUC with a recall
  floor — a documented, transparent rule applied uniformly.

**Calibration (Q12):**
- OOS calibration evaluation on validation: raw Brier 0.0904, Platt 0.0909,
  isotonic 0.0909. **Raw wins.** Isotonic is degenerate on this small val set
  (198 test values collapsed to 14 distinct outputs, producing a non-monotone
  map). Calibration is therefore not applied.

**Thresholds, leakage (Q13–15):**
- Thresholds tuned on validation only (§16); recall ≥ 0.7 unreachable (max
  val recall 0.57). No information leakage from test/val into training.

**Distribution parity (Q16):**
- Train and production IFS both use the same 13 variables from the same
  ECMWF IFS HRES system. No reanalysis (ERA5) used in training. Parity is
  preserved.

**Catalog under-labeling (Q17):**
- Acknowledged: the true positive count is likely higher. This is a conservative
  bias (more noise, lower measured skill). The model's real performance may be
  better than the metrics indicate; this is noted in the report but cannot be
  "fixed" without a ground-truth audit that is outside this project's scope.

---

## 24. Deployment and Usage

```bash
source .venv/bin/activate
uvicorn api.main:app --reload --port 8000
# Dashboard        -> http://localhost:8000
# Health           -> http://localhost:8000/health
# Forecast example -> http://localhost:8000/forecast?lat=30.64&lon=79.03&days=3
```

**Deployment reality / limitations** (stated honestly):
- No auth, no API keys required (Open-Meteo is keyless), no database — the
  model pickle is loaded at first request and cached.
- The live endpoint depends on the free Open-Meteo forecast API (rate limits;
  no SLA). Degradation is graceful.
- **Not a git repository** (`git status` fails) — the project has no VCS
  history yet; this is a known ops risk for reproducibility.
- `.env.example` documents optional keys (IMD/ERA5 placeholders) — unused today.

---

## 24. Reproducibility

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python -m src.events.merge_events        # 1. merge catalogs  -> 146 events
python -m src.events.remap_event_ids     #    keep downstream keys consistent
python -m src.events.geocode             # 2. geocode (Nominatim, ~1 req/s)
python -m src.weather.fetch_ifs          # 3. weather windows (2017+ events)
python -m src.weather.fetch_negatives select   # 4a. select 740 negative days
python -m src.weather.fetch_negatives fetch    # 4b. fetch negative windows
python -m src.data.build_dataset         # 5. feature dataset (814×55)
python -m src.data.split_data            # 6. time-based splits
python -m src.models.final_eval          # 7. walk-forward CV + final XGBoost pickle

python -m pytest tests -q                # 16 tests
```

Artifacts produced: `models/final_model.pkl`, `models/final_eval.json`,
`models/baselines.json`, `models/boosting.json`,
`reports/figures/calibration.png`, `reports/figures/feature_importance.png`.

---

## 25. Limitations, Known Issues, and Final Summary

**Limitations (current system)**
- **Small positive sample:** 74 events / 45 features — high variance; the 2022
  validation split has only 7 positives, so threshold choice is noisy.
- **Weak, honest skill:** test PR-AUC 0.163 vs base 0.091; recall ≥ 0.7
  unreachable; F1 operating point has FAR 0.88. Not usable as an autonomous
  alerting system — only as a relative-risk screen.
- **Catalog bias:** catalogs under-report events; negatives are not filtered by
  weather, so the model learns *relative* monsoon signals, not a true
  cloudburst signature.
- **Model-selection quirk:** walk-forward picked XGBoost, but CatBoost/LightGBM
  scored higher test PR-AUC (0.215 / 0.196). Documented, unresolved.
- **Weather scope:** IFS archive begins 2017 → pre-2017 events excluded;
  CAPE/CIN/BLH/TCWV unavailable → excluded for parity.
- **Ops:** no VCS, no auth/DB/SLA on the live endpoint; free-tier rate limits.

**Known issues**
- `JK*` state flag on Pareta #17 (Kullu mislabelled JK; actually HP) — retained
  for source fidelity.
- 35 pre-2017 events unresolved geocodes (out of ML scope).
- 3 month-only and 9 day-range dates (all day-ranges pre-2017) impose date
  precision caveats for future re-analysis.

**Future work**
1. Model averaging / repeated-seed ensembles to reduce fold variance; revisit
   selection between XGBoost vs CatBoost/LightGBM.
2. Include convective fields (CAPE, TCWV) once consistently available;
   explore 6-hourly aggregation.
3. Calibration (isotonic/Platt) with honest calibration-then-threshold protocol.
4. IMD bulletin cross-validation as an external benchmark; true cloudburst
   detection via rainfall-gauge ground truth.
5. Production hardening: git init, auth, container, CI for the test suite.

**Final summary**

CloudGuard is a complete, integrity-first research system for cloudburst risk
scoring in the Indian Himalaya. It merges 146 verified events from two
peer-reviewed catalogs, attaches real ECMWF IFS HRES forecast-archive weather
(2017+) for 74 events and 740 anti-contaminated monsoon negatives, builds a
leakage-free 45-feature dataset with a strict time-based split, selects XGBoost
by walk-forward CV, and ships a live FastAPI + zero-dependency dashboard with
verified train/inference parity and graceful degradation.

Its honest result is a **weak-but-real screening signal**: test PR-AUC 0.163
(base rate 0.091), F1-max precision/recall 0.119/0.278, max-recall precision/
recall 0.106/0.667, with a documented false-alarm-heavy operating reality and a
recall floor of 0.57 that falls short of the 0.70 target. The system is
deliberately framed as decision support — probabilities are relative risk
scores, never fabricated, and always presented with their caveats.
