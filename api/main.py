from __future__ import annotations

import datetime as _dt
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from api import facts
from api.geocoding import is_in_india, reverse_geocode, search_places
from api.states import ALL_STATES, ALL_UNION_TERRITORIES, STATE_DISPLAY_NAMES, display_name
from api.predict import RISK_BANDS, RiskPredictor
from api.weather_client import (
    WeatherUnavailableError,
    fetch_hourly,
    get_elevation,
    target_windows,
)
from src.config import DATA_DIR

app = FastAPI(
    title="CloudGuard",
    description="AI-powered cloudburst risk intelligence for India. "
                "Model skill is limited — see /api/model-info for honest metrics.",
    version="1.0.0",
)

_predictor: RiskPredictor | None = None


def predictor() -> RiskPredictor:
    global _predictor
    if _predictor is None:
        _predictor = RiskPredictor()
    return _predictor


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class DayRisk(BaseModel):
    date: str
    probability: float | None = None
    band: dict | None = None
    error: str | None = None


class ForecastResponse(BaseModel):
    lat: float
    lon: float
    elevation: float | None
    location: dict | None = None
    source: str
    model: str
    model_version: str
    generated_at: str
    target_days: list[DayRisk]
    caveats: list[str]
    weather_available: bool


class Health(BaseModel):
    status: str
    model: str | None
    version: str


class GeocodeResult(BaseModel):
    place: str | None
    district: str | None
    state: str | None
    country: str
    lat: float
    lon: float


class RiskScaleResponse(BaseModel):
    bands: list[dict]
    note: str


class ModelInfoResponse(BaseModel):
    model_name: str
    model_type: str
    features_count: int
    weather_source: str
    weather_variables: list[str]
    # What the deployed model actually saw. Distinct from `dataset` below.
    training_events: int
    training_negatives: int
    training_split: dict
    validation_split: str
    test_split: str
    training_years: str
    test_metrics: dict
    operating_points: list[dict]
    precision_at_natural_base_rate: dict
    selection_method: str
    # The catalog and current splits, which have grown past the deployed model.
    event_catalog: dict
    dataset: dict
    model_is_behind_dataset: bool
    dataset_note: str
    geographic_coverage: str
    geographic_limitation: str
    limitations: list[str]


class EventItem(BaseModel):
    event_id: str
    date: str
    location: str
    district: str | None = None
    # `state` stays the internal code; `state_name` is what the UI renders.
    state: str
    state_name: str | None = None
    region: str | None = None
    lat: float | None = None
    lon: float | None = None
    rainfall: str | None = None
    verification_status: str | None = None
    confidence: str | None = None
    source: str | None = None
    source_url: str | None = None


class StatesResponse(BaseModel):
    codes: dict[str, str]
    states: list[str]
    union_territories: list[str]


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@app.get("/health", response_model=Health)
def health() -> Health:
    return Health(status="ok", model="xgboost", version="1.0.0")


# ---------------------------------------------------------------------------
# Forecast (preserves existing pipeline exactly)
# ---------------------------------------------------------------------------

def _forecast_caveats() -> list[str]:
    """Caveats phrased with the deployed model's own measured numbers."""
    model = facts.model_facts()
    tm = model["test_metrics"]
    f1_op = model["operating_points"][0]
    natural = model["precision_at_natural_base_rate"].get("q=0.02")
    return [
        f"Model skill is limited: PR-AUC {tm['pr_auc']} on held-out 2023-24 "
        f"(base rate {tm['base_rate']}).",
        "Scores are relative risk, not calibrated probabilities.",
        f"High false-alarm rate: at the warning threshold only {f1_op['precision']:.0%} of "
        f"warnings were real events on the test set. Verify with IMD before acting.",
        f"Precision degrades at natural (much rarer) cloudburst rates — roughly "
        f"{natural:.0%} at a 2% base rate.",
        "ML model validated primarily for the Indian Himalayan Region.",
    ]


@app.get("/forecast", response_model=ForecastResponse)
def forecast(
    lat: float = Query(..., ge=0, le=40),
    lon: float = Query(..., ge=60, le=100),
    days: int = Query(3, ge=1, le=7),
) -> ForecastResponse:
    """Daily cloudburst risk for the next `days` days at (lat, lon).

    Feature construction and weather source (ECMWF IFS HRES, same 13 variables)
    match the training pipeline exactly. If the weather service fails, the API
    degrades gracefully: weather_available=False, no fabricated probabilities.
    """
    # India boundary validation
    if not is_in_india(lat, lon):
        raise HTTPException(
            status_code=400,
            detail="CloudGuard currently supports locations within India. "
                   "Coordinates are outside the India bounding box.",
        )

    # Reverse geocode for location info
    location_info = None
    try:
        # Same canonical state spelling as the geocoding endpoints, so the
        # forecast header and the event catalog never disagree on a name.
        location_info = _normalise_state(reverse_geocode(lat, lon))
    except Exception:
        pass

    try:
        elevation = get_elevation(lat, lon)
    except Exception:
        elevation = None
    try:
        hourly = fetch_hourly(lat, lon, elevation, past_days=3, forecast_days=days + 2)
        today = _dt.datetime.now(_dt.timezone.utc).astimezone(
            _dt.timezone(_dt.timedelta(hours=5, minutes=30))
        ).date()
        windows = target_windows(hourly, target_days=days, today=today)
        if not windows:
            raise WeatherUnavailableError("no complete feature windows could be built")
        risks = predictor().predict_days(windows)
        weather_ok = True
    except WeatherUnavailableError:
        risks = []
        weather_ok = False
        return ForecastResponse(
            lat=lat, lon=lon, elevation=elevation, location=location_info,
            source="ecmwf_ifs (open-meteo)", model="xgboost", model_version="1.0.0",
            generated_at=_dt.datetime.now(_dt.timezone.utc).isoformat(),
            target_days=[], caveats=["Weather data temporarily unavailable"],
            weather_available=False,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"internal error: {type(e).__name__}") from e

    return ForecastResponse(
        lat=lat, lon=lon, elevation=elevation, location=location_info,
        source="ecmwf_ifs (open-meteo)", model="xgboost", model_version="1.0.0",
        generated_at=_dt.datetime.now(_dt.timezone.utc).isoformat(),
        target_days=[DayRisk(**r) for r in risks],
        caveats=_forecast_caveats(),
        weather_available=weather_ok,
    )


# ---------------------------------------------------------------------------
# Geocoding endpoints
# ---------------------------------------------------------------------------

def _normalise_state(result: dict) -> dict:
    """Put geocoder state spellings onto the site's canonical names.

    Nominatim says "Jammu and Kashmir" while the catalog says "Jammu & Kashmir";
    without this the same place reads differently on the forecast page and in
    the event table.
    """
    if result.get("state"):
        result = {**result, "state": display_name(result["state"])}
    return result


@app.get("/api/geocode", response_model=list[GeocodeResult])
def api_geocode(
    query: str = Query(..., min_length=1, max_length=200),
    limit: int = Query(5, ge=1, le=10),
) -> list[GeocodeResult]:
    """Forward geocode: search for a place name → coordinates."""
    results = search_places(query, limit=limit)
    return [GeocodeResult(**_normalise_state(r)) for r in results]


@app.get("/api/reverse-geocode", response_model=GeocodeResult)
def api_reverse_geocode(
    lat: float = Query(..., ge=0, le=40),
    lon: float = Query(..., ge=60, le=100),
) -> GeocodeResult:
    """Reverse geocode: coordinates → place/district/state."""
    result = reverse_geocode(lat, lon)
    return GeocodeResult(**_normalise_state(result))


# ---------------------------------------------------------------------------
# Events endpoint
# ---------------------------------------------------------------------------

_events_cache: list[dict] | None = None


# Rainfall columns from most to least specific. The catalog records these only
# where a source stated them; almost every event has none, and the UI says so
# rather than inventing a value.
_RAINFALL_COLUMNS = [
    ("rainfall_15min", "15 min"),
    ("rainfall_30min", "30 min"),
    ("rainfall_1h", "1 h"),
    ("rainfall_3h", "3 h"),
    ("rainfall_6h", "6 h"),
    ("rainfall_24h", "24 h"),
]


def _rainfall(row) -> str | None:
    """Most specific recorded rainfall for an event, as 'NN mm / 1 h'.

    Returns None when no source reported a figure -- never a substitute value.
    """
    for column, window in _RAINFALL_COLUMNS:
        value = row.get(column)
        if pd.notna(value):
            try:
                return f"{float(value):g} mm / {window}"
            except (TypeError, ValueError):
                return f"{value} / {window}"
    return None


def _text(row, column: str) -> str | None:
    value = row.get(column)
    if not pd.notna(value):
        return None
    text = str(value).strip()
    return text or None


def _load_events() -> list[dict]:
    global _events_cache
    if _events_cache is not None:
        return _events_cache
    verified_path = DATA_DIR / "cloudburst_events_verified_india.csv"
    unconfirmed_path = DATA_DIR / "cloudburst_events_unconfirmed_india.csv"
    if not verified_path.exists():
        _events_cache = []
        return _events_cache
    all_events = []
    for path, v_status in [(verified_path, "VERIFIED_CLOUDBURST"), (unconfirmed_path, "UNCERTAIN")]:
        if not path.exists():
            continue
        df = pd.read_csv(path)
        for _, row in df.iterrows():
            code = str(row.get("state", "") or "")
            all_events.append({
                "event_id": str(row.get("event_id", "")),
                "date": str(row.get("date", "")),
                "location": str(row.get("place", "")),
                "district": _text(row, "district"),
                "state": code,
                "state_name": display_name(code),
                "region": _text(row, "region"),
                "lat": float(row["latitude"]) if pd.notna(row.get("latitude")) else None,
                "lon": float(row["longitude"]) if pd.notna(row.get("longitude")) else None,
                "rainfall": _rainfall(row),
                "verification_status": str(row.get("verification_status", v_status)),
                "confidence": _text(row, "confidence"),
                "source": _text(row, "source"),
                "source_url": _text(row, "source_url"),
            })
    _events_cache = all_events
    return all_events


@app.get("/api/events", response_model=list[EventItem])
def api_events(
    state: str | None = Query(None),
    region: str | None = Query(None),
    verification: str | None = Query(None),
) -> list[EventItem]:
    """Historical cloudburst events catalog across India.

    `state` accepts either the internal code (UK) or the full display name
    ("Uttarakhand"), since the UI only ever knows the latter.
    """
    events = _load_events()
    if state:
        wanted = display_name(state)
        events = [e for e in events
                  if e["state_name"] == wanted
                  or state.upper() == (e["state"] or "").upper()]
    if region:
        events = [e for e in events if region.lower() in (e.get("region") or "").lower()
                  or region.lower() in (e["location"] or "").lower()]
    if verification:
        events = [e for e in events if verification.upper() in (e.get("verification_status") or "").upper()]
    return [EventItem(**e) for e in events]


@app.get("/api/states", response_model=StatesResponse)
def api_states() -> StatesResponse:
    """Canonical state/UT display names.

    Served so the frontend never hardcodes a second copy of the mapping; the
    UI resolves codes through this and shows full names only.
    """
    return StatesResponse(
        codes=dict(STATE_DISPLAY_NAMES),
        states=list(ALL_STATES),
        union_territories=list(ALL_UNION_TERRITORIES),
    )


# ---------------------------------------------------------------------------
# Model info endpoint (reads from actual artifacts, never fabricated)
# ---------------------------------------------------------------------------

@app.get("/api/model-info", response_model=ModelInfoResponse)
def api_model_info() -> ModelInfoResponse:
    """Actual model metadata and honest performance metrics.

    Every figure is derived from an artifact on disk via `api.facts`, so the
    numbers shown on the site always match the model and data that ship with
    it. Model counts and dataset counts are reported separately: the catalog
    and splits have grown since the deployed model was fitted, and presenting
    the model's metrics beside the larger dataset would imply it was evaluated
    on samples it never saw.
    """
    model = facts.model_facts()
    cat = facts.catalog()
    data = facts.dataset()
    stale = facts.is_model_stale()

    test = model["test"]
    dataset_test = data["splits"]["test"]
    himalayan = data["himalayan_positives"]
    total_pos = data["positives"]

    dataset_note = (
        f"The deployed model was fitted on {model['train']['n'] + model['validation']['n'] + test['n']} "
        f"samples ({facts._MODEL_DATASET_POSITIVES} positives). The catalog has since expanded to "
        f"{cat['total']} events and the ML splits to {data['total']} samples "
        f"({total_pos} positives); the model has not been retrained on them. "
        f"All metrics below are from the {test['n']}-sample test set the deployed "
        f"model was actually evaluated on."
    ) if stale else (
        f"Model and dataset are in sync ({data['total']} samples)."
    )

    return ModelInfoResponse(
        model_name=model["name"],
        model_type="Gradient Boosted Trees (XGBoost)",
        features_count=len(predictor().features),
        weather_source="ECMWF IFS HRES via Open-Meteo",
        weather_variables=[
            "temperature_2m", "relative_humidity_2m", "dew_point_2m",
            "precipitation", "surface_pressure", "pressure_msl",
            "cloud_cover", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high",
            "wind_speed_10m", "wind_direction_10m", "wind_gusts_10m",
        ],
        training_events=model["train"]["positives"],
        training_negatives=model["train"]["negatives"],
        training_split=model["train"],
        validation_split=f"2022 ({model['validation']['positives']} positive events "
                         f"of {model['validation']['n']} samples)",
        test_split=f"2023-2024 ({test['positives']} positive events "
                   f"of {test['n']} samples)",
        training_years="2017-2021",
        test_metrics=model["test_metrics"],
        operating_points=model["operating_points"],
        precision_at_natural_base_rate=model["precision_at_natural_base_rate"],
        selection_method="Repeated leave-one-year-out CV (2018-2021, 5 seeds), "
                         "mean PR-AUC with recall floor 0.30",
        event_catalog=cat,
        dataset=data,
        model_is_behind_dataset=stale,
        dataset_note=dataset_note,
        geographic_coverage=f"India weather coverage (ECMWF IFS HRES, all regions). "
                            f"ML validated: Indian Himalayan Region only "
                            f"({himalayan}/{total_pos} labelled events).",
        geographic_limitation=(
            f"{himalayan} of the {total_pos} labelled events in the ML dataset are from "
            f"the Himalayan region (UK, JK, HP, LA); only "
            f"{data['non_himalayan_positives']} are from the Western Ghats (KL). "
            f"All {dataset_test['positives']} positives in the held-out test window are "
            f"Himalayan. Nationwide predictions are relative risk scores; geographic "
            f"validity is unverified outside the IHR."
        ),
        limitations=[
            "Probabilities are relative risk scores, not calibrated probabilities.",
            f"High false-alarm rate (FAR {model['operating_points'][0]['false_alarm_rate']:.2f} "
            f"at the F1-max threshold): "
            f"{model['operating_points'][0]['fp']} false alarms for "
            f"{model['operating_points'][0]['tp']} correct warnings on the test set.",
            "Recall >= 0.7 is not achievable (max validation recall: 0.57).",
            f"Small positive sample ({total_pos} labelled events) limits statistical power.",
            f"{himalayan}/{total_pos} labelled events are Himalayan — no nationwide ML validation.",
            "Zero verified cloudburst events from Northeast, Eastern, Central India in dataset.",
            "Catalog may under-report events; true positive count likely higher.",
            *(["Deployed model predates the current dataset — see dataset_note."] if stale else []),
        ],
    )


# ---------------------------------------------------------------------------
# Risk scale endpoint
# ---------------------------------------------------------------------------

@app.get("/api/risk-scale", response_model=RiskScaleResponse)
def api_risk_scale() -> RiskScaleResponse:
    """Risk scale bands with documentation of how they were determined.

    Bands are derived from validation-set threshold tuning (F1-max = 0.08,
    max-recall = 0.01). They are NOT calibrated event probabilities.
    They are relative-risk presentation bands based on model output thresholds.
    """
    model = facts.model_facts()
    data = facts.dataset()
    f1_op = model["operating_points"][0]

    # Band edges come from RISK_BANDS so the scale shown on the site can never
    # disagree with the thresholds the predictor actually applies.
    colors = {
        "CLOUDBURST WARNING": "#dc2626",
        "ELEVATED WATCH": "#d97706",
        "LOW": "#16a34a",
    }
    descriptions = {
        "CLOUDBURST WARNING": "High relative risk. Verify with IMD bulletins.",
        "ELEVATED WATCH": "Elevated relative risk. Monitor forecasts closely.",
        "LOW": "No elevated model signal.",
    }
    upper = 1.0
    bands = []
    for threshold, level, _advice in RISK_BANDS:
        bands.append({
            "level": level,
            "min": threshold,
            "max": upper,
            "color": colors[level],
            "description": descriptions[level],
        })
        upper = threshold

    return RiskScaleResponse(
        bands=bands,
        note=f"Bands are derived from validation-set threshold tuning "
             f"(F1-max = {RISK_BANDS[0][0]}, max-recall = {RISK_BANDS[1][0]}). They are "
             f"relative-risk presentation bands, NOT calibrated event probabilities. "
             f"The deployed model was trained on {model['train']['positives']} cloudburst "
             f"events (2017-2021) with IFS HRES weather data and tested on "
             f"{model['test']['positives']} held-out events from 2023-2024: "
             f"PR-AUC {model['test_metrics']['pr_auc']} at a "
             f"{model['test_metrics']['base_rate']} base rate, precision "
             f"{f1_op['precision']} at the warning threshold. "
             f"{data['himalayan_positives']}/{data['positives']} labelled events are "
             f"Himalayan. See /api/model-info for full details.",
    )


# ---------------------------------------------------------------------------
# Static files (MUST be last — catches all unmatched routes)
# ---------------------------------------------------------------------------

app.mount("/", StaticFiles(directory="api/static", html=True), name="static")
