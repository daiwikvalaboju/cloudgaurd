# Phase 2 — Dataset Assembly Report

Date: 2026-08-16 · Status: COMPLETE

## 2.1 Weather source verification (IFS HRES forecast archive)

Confirmed live against the Open-Meteo Historical Forecast API (`models=ecmwf_ifs`,
i.e. ECMWF IFS HRES 9km):

- **Archive coverage starts 2017-01-01** (verified: 2016 returns no data, 2017-08 has
  full coverage). The 0.25° and AIFS archives start later (2024-02, 2025-02), so
  `ecmwf_ifs` (HRES) is the only ECMWF model with full 2017–2025 coverage.
- **13 core variables are consistently present in every archive year AND in the live
  forecast API** (identical set → training/inference parity):
  temperature_2m, relative_humidity_2m, dew_point_2m, precipitation,
  surface_pressure, pressure_msl, cloud_cover, cloud_cover_low/mid/high,
  wind_speed_10m, wind_direction_10m, wind_gusts_10m.
- **Variables NOT usable**: CAPE, lifted_index, convective_inhibition,
  freezing_level_height, BLH, total column water vapour, and all 850hPa-level
  fields. They are either absent from the HRES archive, or present only in 2025+
  (BLH, TCWV), or present only in the live forecast (CAPE, CIN) — using them would
  break train/inference parity. This is a deliberate, documented exclusion.
- Elevation downscaling (Open-Meteo 90 m DEM, `elevation=` param) is applied per
  location so valley cells get physically representative temperature/pressure.

See `src/weather/fetch_ifs.py` and `src/config.py` (`CORE_VARIABLES`).

## 2.2 Project skeleton

```
ehds/
  data/ raw|processed|weather(ifs/, ifs_neg/)|events
  models/ reports/ notebooks/ src/{events,weather,data,models,utils}/ api/ frontend/ tests/ docs/
  src/config.py  requirements.txt  README.md  .env.example
```

## 2.3 Event merge (147 unique events)

- Pareta & Pareta (2025, Natural Hazards) Table 1: 116 rows (1970–2024).
- Khanduri (2020) Table 2: 50 Uttarakhand rows (1970–2019).
- Manual same-event mapping (20 Khanduri rows merged to Pareta rows), individually
  verified against damage/impact figures — mapping embedded in
  `src/events/merge_events.py` (`MANUAL_MATCH`); rationale in
  `docs/event-merge-notes.md`.
- Result: 147 unique events (96 pareta-only, 31 khanduri-only, 20 merged);
  113 UK, 18 JK, 15 HP, 1 JK*.
- Date precision: 135 exact-day, 9 day-range, 3 month-only.

## 2.4 Geocoding (147/147)

- Nominatim (OSM) with district verification; 25+ locations manually overridden
  with researched coordinates (`data/events/manual_overrides.csv`, coord_source +
  note columns). 36 unresolved rows are all pre-2017 (excluded from training).
- **All 74 training-window events (2017+) have coordinates.**
- coord_source flags: nominatim / nominatim_low_confidence / manual{,_tehsil,
  _district,_exact}. District-level approximations are documented per event.

## 2.5 Weather windows (74/74 events, 0 failures)

- Window = [event_date − 3d, event_date + 1d] IST, hourly, 120 h, elevation-downscaled.
- Saved as `data/weather/ifs/{event_id}.parquet`; manifest
  `data/weather/ifs_manifest.csv`. Null cells: 0.

## 2.6 Negative samples (740)

- 10 per positive, same grid cell (~100 m key), same year, monsoon months (Jun–Sep).
- **Exclusions**: any day within ±3 d of the anchor event or of any other known
  event at the same cell (fixed float-key bug in `_cell_key`, re-verified).
- **No weather-based filtering** (avoid biasing negatives dry).
- Saved as `data/weather/ifs_neg/{event_id}_{date}.parquet`; manifest 740/740 ok.
- Verified: **0 negatives within ±3 d of a same-cell positive** (no label leakage).

## 2.7 Training DataFrame (`data/processed/dataset_raw.csv`)

- 814 rows = 74 positives + 740 negatives (10:1).
- 45 numeric features from the 72 h window ending 24 h before the target day
  (strictly no event-day hours → model predicts next-day cloudburst).
  Includes precip totals/intensity (1/3/6 h maxima), temperature/RH/dewpoint
  statistics, pressure level/trend, cloud-cover low/mid/high, wind speed/gusts,
  circular wind direction stats, and derived convective proxies (RH×low-cloud).
- Null feature cells: 0. Metadata columns: label, event_id, date, year, month,
  location, state, lat, lon, sample_type.

## Known limitations (documented, not faked)

- Training is limited to 2017+ (IFS HRES archive start); pre-2017 events are
  excluded from IFS training. ERA5-based supplementary validation is out of scope
  for Phase 2 (approved plan).
- Catalogs under-report; unreported cloudburst days may exist among negatives
  (acknowledged in README; no weather-based filtering added).
- ~6 district/tehsil-level coordinates are approximate (documented per row).
- Validation-size caveat for later phases: 2022 has only 7 events.
