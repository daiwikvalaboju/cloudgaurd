# Phase 8 — FastAPI Prediction Service

Date: 2026-08-16 · Status: COMPLETE

## Endpoints

- `GET /health` → `{status, model}`.
- `GET /forecast?lat=..&lon=..&days=1..4` → daily risk for the next `days` days:
  - `target_days[]`: `{date, probability, band{level, advice, threshold}, error?}`.
  - `caveats[]`, `weather_available`, `elevation`, `source`, `model`, `generated_at`.

Run with `uvicorn api.main:app --reload` (project root, `.venv`).

## Train/inference parity (verified)

- Same model `ecmwf_ifs`, same 13 core variables, same `Asia/Kolkata` timezone.
- Production window = 72 hourly values starting at `(D-3) 05:30 IST`, i.e. `(D-3) 05:30 → (D) 04:30 IST`
  — verified identical to the training parquet slicing (`fetch_ifs.py` + `build_dataset.py`).
- Verified on 5 real training events: reconstructed window features match the training
  dataset features **exactly** (0 mismatches across all 45 features).
- Live data source: `https://api.open-meteo.com/v1/forecast` with `past_days=3` +
  `forecast_days`, elevation downscaled via the Open-Meteo elevation API (cached per coordinate).

## Graceful degradation

On any weather-service failure (network, 503, no data, incomplete windows) the API returns
`200` with `weather_available=false`, `target_days=[]` and the caveat
"Weather data temporarily unavailable" — **no fabricated probabilities, ever**.

## Honest caveats returned to clients

- Model skill is limited: test PR-AUC 0.16 vs base rate 0.09 (Phase 7).
- Probabilities are relative risk scores, not calibrated probabilities.
- High expected false-alarm rate; verify with IMD before acting.
- Precision will be lower at the natural (much rarer) cloudburst rate.

## Files

- `api/main.py` — FastAPI app.
- `api/weather_client.py` — elevation cache, live IFS fetch, IST-window construction.
- `api/predict.py` — `RiskPredictor` (loads `models/final_model.pkl`, builds features,
  maps probability → risk band).
