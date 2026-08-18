from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.weather_client import WeatherUnavailableError

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_index_served():
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]


def test_forecast_response_shape():
    """Against the live weather service (may be skipped if offline)."""
    try:
        r = client.get("/forecast", params={"lat": 30.64, "lon": 79.03, "days": 3})
    except Exception:
        pytest.skip("live weather service unavailable")
    assert r.status_code == 200
    j = r.json()
    assert j["weather_available"] is True
    assert len(j["target_days"]) >= 1
    for d in j["target_days"]:
        assert 0.0 <= d["probability"] <= 1.0
        assert d["band"]["level"] in ("LOW", "ELEVATED WATCH", "CLOUDBURST WARNING")


def test_forecast_graceful_degradation_on_weather_failure():
    with patch("api.main.fetch_hourly", side_effect=WeatherUnavailableError("down")):
        r = client.get("/forecast", params={"lat": 30.64, "lon": 79.03, "days": 3})
    assert r.status_code == 200
    j = r.json()
    assert j["weather_available"] is False
    assert j["target_days"] == []
    assert "unavailable" in j["caveats"][0].lower()


def test_forecast_validates_coordinates():
    r = client.get("/forecast", params={"lat": 90.5, "lon": 79.03})
    assert r.status_code == 422


def test_forecast_rejects_outside_india():
    """Coordinates outside India bounding box return 400."""
    r = client.get("/forecast", params={"lat": 35.0, "lon": 65.0})  # Central Asia, within query range
    assert r.status_code == 400
    assert "India" in r.json()["detail"]


def test_geocode_returns_results():
    r = client.get("/api/geocode", params={"query": "Chennai"})
    assert r.status_code == 200
    results = r.json()
    assert isinstance(results, list)
    assert len(results) >= 1
    first = results[0]
    assert "place" in first
    assert "lat" in first and "lon" in first


def test_reverse_geocode_returns_results():
    r = client.get("/api/reverse-geocode", params={"lat": 13.0827, "lon": 80.2707})
    assert r.status_code == 200
    j = r.json()
    assert "place" in j
    assert "state" in j
    assert j["lat"] == 13.0827


def test_events_returns_list():
    r = client.get("/api/events")
    assert r.status_code == 200
    events = r.json()
    assert isinstance(events, list)
    assert len(events) >= 100
    first = events[0]
    assert "event_id" in first
    assert "date" in first
    assert "location" in first


def test_events_filter_by_state():
    """Filtering by full display name works and actually returns rows.

    This previously passed vacuously: the filter compared "Uttarakhand" against
    the stored code "UK", matched nothing, and all([]) is True.
    """
    r = client.get("/api/events", params={"state": "Uttarakhand"})
    assert r.status_code == 200
    events = r.json()
    assert len(events) > 0
    assert all(e["state_name"] == "Uttarakhand" for e in events)

    by_code = client.get("/api/events", params={"state": "UK"}).json()
    assert len(by_code) == len(events)


def test_model_info():
    r = client.get("/api/model-info")
    assert r.status_code == 200
    j = r.json()
    assert j["model_name"] == "XGBoost"
    assert j["features_count"] == 45
    assert "pr_auc" in j["test_metrics"]
    assert len(j["limitations"]) >= 3


def test_risk_scale():
    r = client.get("/api/risk-scale")
    assert r.status_code == 200
    j = r.json()
    assert len(j["bands"]) == 3
    levels = [b["level"] for b in j["bands"]]
    assert "CLOUDBURST WARNING" in levels
    assert "ELEVATED WATCH" in levels
    assert "LOW" in levels


def test_forecast_page_served():
    r = client.get("/forecast.html")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]


def test_events_page_served():
    r = client.get("/events.html")
    assert r.status_code == 200


def test_technology_page_served():
    r = client.get("/technology.html")
    assert r.status_code == 200


def test_history_page_served():
    r = client.get("/history.html")
    assert r.status_code == 200


def test_events_filter_by_region():
    """Events API supports region filtering."""
    r = client.get("/api/events", params={"region": "Himalayan"})
    assert r.status_code == 200
    events = r.json()
    assert len(events) >= 100
    assert all("himalayan" in (e.get("region") or "").lower() or
               "himalayan" in (e.get("location") or "").lower() or
               "himalayan" in (e.get("state") or "").lower()
               for e in events)


def test_events_filter_by_verification():
    """Events API supports verification_status filtering."""
    r = client.get("/api/events", params={"verification": "VERIFIED"})
    assert r.status_code == 200
    events = r.json()
    assert len(events) >= 100
    assert all("VERIFIED" in (e.get("verification_status") or "") for e in events)


def test_events_include_new_regions():
    """Events from new regions (non-Himalayan) are present."""
    r = client.get("/api/events")
    assert r.status_code == 200
    events = r.json()
    states = {e["state"] for e in events}
    assert "UK" in states  # Uttarakhand (original)
    assert "KL" in states  # Kerala (new)
    assert "LA" in states  # Ladakh (new)
    assert len(states) >= 6


def test_model_info_geographic_coverage():
    """Model info includes honest geographic coverage."""
    r = client.get("/api/model-info")
    assert r.status_code == 200
    j = r.json()
    assert "Himalayan" in j["geographic_coverage"]
    assert "Himalayan" in j["geographic_limitation"]
    assert len(j["limitations"]) >= 5


def test_svg_logo_exists():
    """SVG logo file is served."""
    r = client.get("/img/logo.svg")
    assert r.status_code == 200
    assert "svg" in r.headers.get("content-type", "")


def test_dataset_verified_schema():
    """Verified events CSV has correct schema."""
    import csv
    from pathlib import Path
    path = Path("data/cloudburst_events_verified_india.csv")
    assert path.exists()
    with open(path) as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    assert len(rows) >= 150
    required = {"event_id", "date", "latitude", "longitude", "place", "state",
                "region", "verification_status", "confidence", "source"}
    assert required.issubset(set(rows[0].keys()))
    for row in rows:
        assert row["verification_status"] == "VERIFIED_CLOUDBURST"
        assert row["event_id"].startswith("CB")


def test_dataset_unconfirmed_schema():
    """Unconfirmed events CSV has correct schema."""
    import csv
    from pathlib import Path
    path = Path("data/cloudburst_events_unconfirmed_india.csv")
    assert path.exists()
    with open(path) as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    assert len(rows) >= 20
    for row in rows:
        assert row["verification_status"] in ("UNCERTAIN", "EXTREME_RAINFALL_NOT_CONFIRMED")


def test_sources_csv_exists():
    """Sources CSV provides provenance for all events."""
    import csv
    from pathlib import Path
    path = Path("data/sources.csv")
    assert path.exists()
    with open(path) as f:
        rows = list(csv.DictReader(f))
    assert len(rows) >= 170
    for row in rows:
        assert row["event_id"].startswith("CB")
        assert row["retrieval_date"] == "2026-08-16"


def test_dataset_geographic_coverage():
    """Dataset spans multiple Indian states."""
    import csv
    from pathlib import Path
    path = Path("data/cloudburst_events_verified_india.csv")
    with open(path) as f:
        rows = list(csv.DictReader(f))
    states = {r["state"] for r in rows}
    regions = {r["region"] for r in rows}
    assert len(states) >= 4
    assert "Himalayan" in regions
    assert "Western Ghats" in regions


def test_model_loads_and_predicts():
    """v1 model loads and produces valid predictions."""
    from api.predict import RiskPredictor
    rp = RiskPredictor()
    assert rp.model is not None
    assert rp.features is not None
    assert len(rp.features) == 45


# ---------------------------------------------------------------------------
# Displayed-number integrity
#
# Every figure the website shows must be traceable to an artifact on disk.
# These tests fail if a number is hardcoded and then drifts away from the data
# or model that actually ships.
# ---------------------------------------------------------------------------

def test_model_info_catalog_counts_match_csvs():
    """Catalog counts in the API equal the rows in the catalog CSVs."""
    import csv
    from pathlib import Path

    def rowcount(name):
        with open(Path("data") / name) as f:
            return len(list(csv.DictReader(f)))

    j = client.get("/api/model-info").json()
    cat = j["event_catalog"]
    assert cat["verified"] == rowcount("cloudburst_events_verified_india.csv")
    assert cat["unconfirmed"] == rowcount("cloudburst_events_unconfirmed_india.csv")
    assert cat["total"] == cat["verified"] + cat["unconfirmed"]


def test_events_endpoint_returns_whole_catalog():
    """/api/events serves exactly the catalog it reports."""
    j = client.get("/api/model-info").json()
    events = client.get("/api/events").json()
    assert len(events) == j["event_catalog"]["total"]
    verified = [e for e in events if (e["verification_status"] or "").startswith("VERIFIED")]
    assert len(verified) == j["event_catalog"]["verified"]


def test_model_info_dataset_counts_match_splits_file():
    """Dataset counts in the API equal the rows in dataset_splits.csv."""
    import csv
    from pathlib import Path

    with open(Path("data/processed/dataset_splits.csv")) as f:
        rows = list(csv.DictReader(f))

    data = client.get("/api/model-info").json()["dataset"]
    assert data["total"] == len(rows)
    assert data["positives"] == sum(int(float(r["label"])) for r in rows)
    for name, summary in data["splits"].items():
        assert summary["n"] == sum(1 for r in rows if r["split"] == name)


def test_test_metrics_match_the_set_they_were_computed_on():
    """Reported test size must come from the eval artifact, not the newer splits.

    This is the regression that motivated `api.facts`: the endpoint used to
    quote PR-AUC from a 198-sample evaluation while advertising a 220-sample
    test set, implying the model had been scored on samples it never saw.
    """
    import json
    from pathlib import Path

    eval_data = json.loads(Path("models/final_eval.json").read_text())
    j = client.get("/api/model-info").json()
    tm = j["test_metrics"]

    assert tm["test_total"] == eval_data["test_metrics_raw"]["n"]
    assert tm["test_positives"] == eval_data["test_metrics_raw"]["n_pos"]
    assert tm["pr_auc"] == round(eval_data["test_metrics_raw"]["pr_auc"], 3)
    assert tm["base_rate"] == round(tm["test_positives"] / tm["test_total"], 3)
    assert str(tm["test_positives"]) in j["test_split"]


def test_model_split_counts_are_internally_consistent():
    """Train/val/test partition the model's own dataset without overlap."""
    from api import facts

    j = client.get("/api/model-info").json()
    train, val = j["training_split"], facts.model_facts()["validation"]
    test = facts.model_facts()["test"]

    assert train["n"] + val["n"] + test["n"] == facts._MODEL_DATASET_TOTAL
    assert (train["positives"] + val["positives"] + test["positives"]
            == facts._MODEL_DATASET_POSITIVES)
    assert train["positives"] + train["negatives"] == train["n"]
    assert j["training_events"] == train["positives"]
    assert j["training_negatives"] == train["negatives"]


def test_stale_model_is_disclosed():
    """If the splits outgrew the model, the site must say so rather than
    silently presenting dataset counts as the model's own."""
    from api import facts

    j = client.get("/api/model-info").json()
    assert j["model_is_behind_dataset"] is facts.is_model_stale()
    if j["model_is_behind_dataset"]:
        assert str(j["dataset"]["total"]) in j["dataset_note"]
        assert str(j["test_metrics"]["test_total"]) in j["dataset_note"]


def test_risk_scale_bands_match_predictor_thresholds():
    """The scale drawn on the site equals the thresholds the predictor applies."""
    from api.predict import RISK_BANDS

    bands = client.get("/api/risk-scale").json()["bands"]
    assert [b["min"] for b in bands] == [t for t, _l, _a in RISK_BANDS]
    assert [b["level"] for b in bands] == [l for _t, l, _a in RISK_BANDS]
    assert bands[0]["max"] == 1.0
    for upper, lower in zip(bands, bands[1:]):
        assert lower["max"] == upper["min"]


def test_geographic_claims_match_the_data():
    """The Himalayan-dominance claim is computed, not asserted."""
    import csv
    from pathlib import Path
    from api.facts import HIMALAYAN_STATES

    with open(Path("data/processed/dataset_splits.csv")) as f:
        positives = [r for r in csv.DictReader(f) if int(float(r["label"])) == 1]
    himalayan = sum(1 for r in positives if r["state"] in HIMALAYAN_STATES)

    j = client.get("/api/model-info").json()
    assert j["dataset"]["himalayan_positives"] == himalayan
    assert f"{himalayan}/{len(positives)}" in j["geographic_coverage"]


def test_no_stale_hardcoded_figures_in_pages():
    """Superseded counts must not survive as static text in the HTML."""
    from pathlib import Path

    stale = {
        "index.html": ["Trained on 91 verified", ">74<", "0.163", "0.589"],
        "technology.html": [">74<", ">740<", "0.119", "0.881", "approximately 7%"],
        "events.html": ["146 verified", "<th>Deaths</th>"],
    }
    for page, needles in stale.items():
        text = (Path("api/static") / page).read_text()
        for needle in needles:
            assert needle not in text, f"{page} still hardcodes {needle!r}"


# ---------------------------------------------------------------------------
# Atmosphere: one reusable layer stack behind every page
# ---------------------------------------------------------------------------

PAGES = ("index.html", "forecast.html", "events.html", "technology.html", "history.html")


def _page(name: str) -> str:
    from pathlib import Path
    return (Path("api/static") / name).read_text()


def test_atmosphere_module_is_served():
    assert client.get("/js/atmosphere.js").status_code == 200
    assert client.get("/css/atmosphere.css").status_code == 200


def test_all_five_pages_load_the_same_atmosphere_module():
    """No page may hand-roll its own copy of the animation."""
    for name in PAGES:
        text = _page(name)
        assert "/js/atmosphere.js" in text, f"{name} missing atmosphere module"
        assert "/css/atmosphere.css" in text, f"{name} missing atmosphere styles"
        assert "/js/rain.js" not in text, f"{name} still references the old rain script"
        # The old per-page inline implementation must be gone.
        assert "createDrops" not in text, f"{name} still inlines animation code"


def test_each_page_declares_an_atmosphere_intensity():
    import re

    expected = {
        "index.html": "strong",
        "forecast.html": "medium",
        "events.html": "soft",
        "technology.html": "minimal",
        "history.html": "minimal",
    }
    for name, level in expected.items():
        match = re.search(r'<body[^>]*data-atmosphere="([a-z]+)"', _page(name))
        assert match, f"{name} has no data-atmosphere attribute"
        assert match.group(1) == level


def test_page_content_layers_above_the_atmosphere():
    """Content sits in .site-content above the stack, which is inert to input.

    If either of these regressed, the atmosphere would paint over the page or
    swallow clicks on maps, dropdowns and Leaflet controls.
    """
    from pathlib import Path

    css = Path("api/static/css/atmosphere.css").read_text()
    stack = css.split("#cloudguard-atmosphere {")[1].split("}")[0]
    assert "position: fixed" in stack
    assert "pointer-events: none" in stack
    assert "z-index: var(--z-atmosphere)" in stack

    content = css.split(".site-content {")[1].split("}")[0]
    assert "z-index: var(--z-content)" in content
    assert "--z-atmosphere: 0" in css and "--z-content: 10" in css

    for name in PAGES:
        assert 'class="site-content"' in _page(name), f"{name} content is not wrapped"


def test_rain_falls_downward():
    """Guards the direction of travel in the animation loop.

    Canvas y grows downward, so gravity is `y += speed` with re-entry above the
    viewport. A negative step here would send the rain up the screen.
    """
    from pathlib import Path

    js = Path("api/static/js/atmosphere.js").read_text()
    assert "d.y += d.speed;" in js, "drops must advance downward each frame"
    assert "d.y -= " not in js, "no upward vertical step is permitted"
    # Re-entry happens above the top edge once a drop clears the bottom.
    assert "if (d.y - d.len > height)" in js


def test_atmosphere_respects_reduced_motion():
    from pathlib import Path

    js = Path("api/static/js/atmosphere.js").read_text()
    css = Path("api/static/css/atmosphere.css").read_text()
    assert "prefers-reduced-motion: reduce" in js
    assert "motionQuery.matches" in js
    # A still frame is still drawn, so the page keeps its atmosphere.
    assert "paint(false)" in js
    assert "@media (prefers-reduced-motion: reduce)" in css


# ---------------------------------------------------------------------------
# State names: codes are internal, full names are what users see
# ---------------------------------------------------------------------------

def test_states_endpoint_lists_every_state_and_ut():
    j = client.get("/api/states").json()
    assert len(j["states"]) == 28
    assert len(j["union_territories"]) == 8
    assert "Uttarakhand" in j["states"]
    assert "Jammu & Kashmir" in j["union_territories"]
    assert "Ladakh" in j["union_territories"]
    assert j["codes"]["UK"] == "Uttarakhand"
    assert j["codes"]["JK"] == "Jammu & Kashmir"
    assert j["codes"]["HP"] == "Himachal Pradesh"


def test_state_display_name_resolution():
    from api.states import code_for, display_name

    assert display_name("UK") == "Uttarakhand"
    assert display_name("jk") == "Jammu & Kashmir"
    # Already-full names pass through, including geocoder spelling variants.
    assert display_name("Uttarakhand") == "Uttarakhand"
    assert display_name("Jammu and Kashmir") == "Jammu & Kashmir"
    assert display_name("NCT of Delhi") == "Delhi"
    assert display_name(None) is None
    assert display_name("  ") is None
    assert code_for("Himachal Pradesh") == "HP"


def test_every_catalog_state_code_resolves_to_a_full_name():
    """No event may reach the UI carrying an unresolved code."""
    from api.states import STATE_DISPLAY_NAMES

    events = client.get("/api/events").json()
    for e in events:
        assert e["state_name"], f"{e['event_id']} has no display name"
        assert e["state_name"] != e["state"], f"{e['event_id']} shows a raw code"
        assert e["state_name"] in STATE_DISPLAY_NAMES.values()


def test_events_page_renders_names_not_codes():
    """The events table must read state_name; a raw code column is a defect."""
    text = _page("events.html")
    assert "state_name" in text
    assert "Not available in source" in text   # honest gap for missing rainfall
    for column in ("District", "Region", "Rainfall", "Confidence"):
        assert f"<th scope=\"col\">{column}" in text or f">{column}<" in text


def test_rainfall_is_never_invented():
    """Only events whose source recorded rainfall may show a figure."""
    import csv
    from pathlib import Path

    recorded = 0
    for name in ("verified", "unconfirmed"):
        with open(Path("data") / f"cloudburst_events_{name}_india.csv") as f:
            for row in csv.DictReader(f):
                if any(row[c] for c in row if c.startswith("rainfall_")):
                    recorded += 1

    with_rainfall = [e for e in client.get("/api/events").json() if e["rainfall"]]
    assert len(with_rainfall) == recorded
    assert all("mm" in e["rainfall"] for e in with_rainfall)


# ---------------------------------------------------------------------------
# India-wide weather coverage
# ---------------------------------------------------------------------------

INDIA_LOCATIONS = [
    ("Chennai", "Tamil Nadu"), ("Mumbai", "Maharashtra"), ("Delhi", "Delhi"),
    ("Kolkata", "West Bengal"), ("Bengaluru", "Karnataka"), ("Hyderabad", "Telangana"),
    ("Warangal", "Telangana"), ("Kochi", "Kerala"), ("Pune", "Maharashtra"),
    ("Ahmedabad", "Gujarat"), ("Jaipur", "Rajasthan"), ("Bhubaneswar", "Odisha"),
    ("Guwahati", "Assam"), ("Srinagar", "Jammu and Kashmir"), ("Leh", "Ladakh"),
]


@pytest.mark.parametrize("place,_state", INDIA_LOCATIONS)
def test_india_locations_geocode_inside_india(place, _state):
    """Every advertised location resolves to coordinates inside India."""
    from api.geocoding import is_in_india

    try:
        r = client.get("/api/geocode", params={"query": place})
    except Exception:
        pytest.skip("geocoding service unavailable")
    if r.status_code != 200 or not r.json():
        pytest.skip(f"geocoder returned nothing for {place}")

    top = r.json()[0]
    assert is_in_india(top["lat"], top["lon"]), f"{place} resolved outside India"
    assert top["country"]


def test_forecast_rejects_and_explains_out_of_bounds():
    r = client.get("/forecast", params={"lat": 35.0, "lon": 65.0})
    assert r.status_code == 400
    detail = r.json()["detail"]
    assert "India" in detail
    # A user-facing sentence, not a raw exception or stack trace.
    assert "Traceback" not in detail and "Error" not in detail


def test_geocoder_state_names_match_catalog_spelling():
    """The same place must read identically on the forecast page and in the table."""
    try:
        r = client.get("/api/reverse-geocode", params={"lat": 34.0837, "lon": 74.7973})
    except Exception:
        pytest.skip("geocoding service unavailable")
    if r.status_code != 200:
        pytest.skip("geocoder unavailable")
    state = r.json().get("state")
    if not state:
        pytest.skip("geocoder returned no state for this point")
    # Never the Nominatim spelling, never a bare code.
    assert state != "Jammu and Kashmir"
    assert state == "Jammu & Kashmir"


def test_landing_page_separates_weather_reach_from_ml_validation():
    """The two coverages must appear as distinct, separately-labelled facts."""
    text = _page("index.html")
    assert 'id="coverage-weather"' in text
    assert 'id="coverage-ml"' in text
    assert "Weather coverage" in text
    assert "ML validated coverage" in text
    # The ML claim must never be widened to the whole country.
    assert "India-wide ML" not in text
    assert "nationwide ML prediction" not in text.lower()


def test_no_page_claims_perfect_accuracy():
    """Guards the standing scientific limits across every page."""
    # Affirmative claims only. A bare word like "guaranteed" is legitimate
    # inside a disclaimer ("do not interpret as guaranteed predictions").
    banned = ["100% accurate", "100% accuracy", "never miss", "replaces imd",
              "guaranteed accuracy", "guaranteed prediction of",
              "predicts every cloudburst", "fully validated nationwide"]
    for name in PAGES:
        low = _page(name).lower()
        for phrase in banned:
            assert phrase.lower() not in low, f"{name} contains {phrase!r}"


def test_every_page_carries_the_imd_disclaimer():
    for name in PAGES:
        text = _page(name)
        assert "footer-disclaimer" in text, f"{name} has no disclaimer"
        assert "does not replace official meteorological warnings" in text
        assert "India Meteorological Department" in text


def test_branding_is_consistent_across_pages():
    for name in PAGES:
        text = _page(name)
        assert "/img/logo-mark.svg" in text, f"{name} does not use the logo mark"
        assert "/img/favicon.svg" in text, f"{name} has no favicon"
        assert 'class="logo-icon"' not in text, f"{name} still uses the CG text placeholder"


def test_logo_assets_exist_and_are_valid_svg():
    import xml.etree.ElementTree as ET
    from pathlib import Path

    for name in ("logo-mark.svg", "logo-mark-light.svg", "logo-horizontal.svg",
                 "logo-horizontal-light.svg", "favicon.svg", "logo.svg"):
        path = Path("api/static/img") / name
        assert path.exists(), f"missing {name}"
        ET.parse(path)                                  # raises on malformed SVG
        assert client.get(f"/img/{name}").status_code == 200


# ---------------------------------------------------------------------------
# Data-quality corrections and score presentation
# ---------------------------------------------------------------------------

def test_ladakh_events_use_the_ladakh_union_territory():
    """Leh and Kargil are in Ladakh UT, not Jammu & Kashmir.

    The catalog records present-day administrative units, so these are `LA`
    regardless of event date (Ladakh separated from J&K on 2019-10-31).
    """
    events = {e["event_id"]: e for e in client.get("/api/events").json()}
    # CB0046 was merged into CB0147 (same 2010-08-06 Leh event), so it is absent.
    for eid in ("CB0045", "CB0047", "CB0063", "CB0064", "CB0065", "CB0067", "CB0147"):
        assert events[eid]["state"] == "LA", f"{eid} is not coded Ladakh"
        assert events[eid]["state_name"] == "Ladakh"

    # No event whose place names Leh, Ladakh or Kargil may still say J&K.
    for e in events.values():
        place = (e["location"] or "").lower()
        if any(t in place for t in ("ladakh", "kargil")) or place.startswith("leh"):
            assert e["state_name"] == "Ladakh", f"{e['event_id']} ({e['location']}) is not Ladakh"


def test_no_internal_notes_in_user_facing_source_fields():
    """Source fields carry provenance only — never editorial corrections."""
    tells = ("source error", "(note:", "TODO", "FIXME", "corrected to", "not UK")
    for e in client.get("/api/events").json():
        src = (e.get("source") or "").lower()
        for tell in tells:
            assert tell.lower() not in src, f"{e['event_id']} source contains {tell!r}: {src!r}"


def test_solan_provenance_is_recovered_not_fabricated():
    """CB0078's editorial note is gone and real provenance took its place.

    The note was never a source. It was replaced by the catalog row the event
    actually came from — Pareta & Pareta (2025) Table 1 S.No 49 — and that row
    cites nothing upstream, so the event may not claim high confidence.
    """
    events = {e["event_id"]: e for e in client.get("/api/events").json()}
    solan = events["CB0078"]
    assert "source error" not in (solan["source"] or "").lower()
    assert "Pareta & Pareta (2025)" in solan["source"]
    assert "S.No 49" in solan["source"]
    assert solan["state_name"] == "Himachal Pradesh"
    assert solan["confidence"] == "medium"
    # The page still renders a genuine gap with this exact wording.
    assert "Source information unavailable" in _page("events.html")


def test_risk_score_is_never_presented_as_a_probability():
    """Scores are relative risk, so no page may append a percent sign to one."""
    import re

    for name in ("forecast.html", "history.html"):
        text = _page(name)
        # `${pct}%` / `.toFixed(1) + '%'` style renderings of a model score.
        assert not re.search(r"\$\{pct\}%", text), f"{name} renders the score as a percentage"
        assert not re.search(r"riskScore \* 100\)\.toFixed\(1\) \+ '%'", text), \
            f"{name} renders a stored score as a percentage"
    assert "not a probability of occurrence" in _page("forecast.html")


def test_forecast_location_state_is_canonical():
    """The forecast header and the event catalog must spell states identically."""
    try:
        r = client.get("/forecast", params={"lat": 34.0837, "lon": 74.7973, "days": 1})
    except Exception:
        pytest.skip("weather service unavailable")
    if r.status_code != 200:
        pytest.skip("forecast unavailable")
    location = r.json().get("location") or {}
    if not location.get("state"):
        pytest.skip("geocoder returned no state")
    assert location["state"] == "Jammu & Kashmir"


# ---------------------------------------------------------------------------
# 2026-08-17 label / date / geographic corrections
#
# Provenance for these is data/corrections_2026_08_17.csv, produced by
# src/data/apply_corrections_2026_08_17.py from the verbatim transcription of
# Pareta & Pareta (2025) Table 1 held in data/raw/pareta_events_raw.md.
# ---------------------------------------------------------------------------

def _verified():
    import csv
    from pathlib import Path
    with open(Path("data/cloudburst_events_verified_india.csv")) as f:
        return {r["event_id"]: r for r in csv.DictReader(f)}


def test_year_transcription_errors_are_corrected():
    """Four events had the year mangled when Table 1 was transcribed."""
    events = _verified()
    for eid, expected, quoted in [
        ("CB0074", "2013-06-16", "June 16-17 2013"),
        ("CB0100", "2018-07-19", "Jul 19-20 2018"),
        ("CB0042", "2019-09-07", "Sep 7-8 2019"),
        ("CB0106", "2022-08-19", "Aug 19-20 2022"),
    ]:
        assert events[eid]["date"] == expected, f"{eid} still holds the wrong year"
        # The raw source must actually say what the correction claims.
        raw = open("data/raw/pareta_events_raw.md").read()
        assert quoted in raw, f"evidence for {eid} not found in the source transcription"


def test_corrected_dates_reach_every_build_input():
    """A catalog fix that never reaches master_events.csv silently does nothing.

    This is the defect that put a 2013 event into the training split as 2017.
    """
    import csv
    from pathlib import Path

    expected = {"CB0074": "2013-06-16", "CB0100": "2018-07-19",
                "CB0042": "2019-09-07", "CB0106": "2022-08-19"}
    for name in ("master_events.csv", "master_events_combined.csv",
                 "event_locations.csv", "event_locations_combined.csv"):
        with open(Path("data/events") / name) as f:
            rows = {r["event_id"]: r for r in csv.DictReader(f)}
        for eid, date in expected.items():
            if eid in rows:
                assert rows[eid]["date"] == date, f"{name} still has a stale date for {eid}"


def test_weather_windows_match_their_event_dates():
    """Every fetched window must bracket the event it claims to describe."""
    import csv
    from datetime import date
    from pathlib import Path

    catalog = _verified()
    with open(Path("data/weather/ifs_manifest.csv")) as f:
        for row in csv.DictReader(f):
            if row["status"] != "ok" or row["event_id"] not in catalog:
                continue
            event_date = date.fromisoformat(catalog[row["event_id"]]["date"])
            start, end = date.fromisoformat(row["start"]), date.fromisoformat(row["end"])
            assert start <= event_date <= end, (
                f"{row['event_id']}: window {start}..{end} does not contain "
                f"the event date {event_date}")
            assert row["date"] == catalog[row["event_id"]]["date"]


def test_ladakh_coordinates_are_leh_not_srinagar():
    events = _verified()
    for eid in ("CB0045", "CB0047"):
        lat, lon = float(events[eid]["latitude"]), float(events[eid]["longitude"])
        assert abs(lat - 34.15) < 0.2 and abs(lon - 77.58) < 0.2, \
            f"{eid} is not at Leh ({lat}, {lon})"
        assert events[eid]["state"] == "LA"


def test_leh_duplicate_is_merged():
    """CB0046 and CB0147 were the same 2010-08-06 Leh cloudburst."""
    events = _verified()
    assert "CB0046" not in events, "the duplicate record is still present"
    kept = events["CB0147"]
    # Provenance from both records is preserved on the survivor.
    assert "Thayyen" in kept["source"] and "Bhan" in kept["source"]
    assert "CB0046" in kept["verification_notes"]

    ids = [e["event_id"] for e in client.get("/api/events").json()]
    assert "CB0046" not in ids
    assert len(ids) == len(set(ids)), "duplicate event ids served by the API"


def test_every_verified_event_has_provenance():
    """No verified cloudburst may rest on an empty source field."""
    missing = [eid for eid, r in _verified().items() if not (r["source"] or "").strip()]
    assert missing == [], f"verified events with no source: {missing}"


def test_restored_provenance_cites_a_real_table_row():
    """Each recovered source must name a row that exists in the transcription."""
    import csv
    import re
    from pathlib import Path

    raw = open("data/raw/pareta_events_raw.md").read()
    with open(Path("data/corrections_2026_08_17.csv")) as f:
        corrections = [r for r in csv.DictReader(f) if r["field"] == "source"]
    assert corrections, "no source restorations recorded"

    cited = []
    for row in corrections:
        m = re.search(r"S\.No (\d+)", row["new"])
        assert m, f"{row['event_id']} has no table row in its citation"
        no = m.group(1)
        assert re.search(rf"^{no} \|", raw, re.M), f"table row {no} does not exist"
        cited.append(no)
    # One event per row: a repeated S.No means an event was mis-attributed.
    assert len(cited) == len(set(cited)), "two events cite the same source row"


def test_bare_catalog_rows_are_not_high_confidence():
    """A row with no upstream citation and no casualty figure cannot be 'high'."""
    import csv
    from pathlib import Path

    with open(Path("data/corrections_2026_08_17.csv")) as f:
        restored = {r["event_id"] for r in csv.DictReader(f) if r["field"] == "source"}
    events = _verified()
    for eid in restored:
        if eid in events and "no upstream citation" in events[eid]["verification_notes"]:
            assert events[eid]["confidence"] != "high", \
                f"{eid} claims high confidence on a bare catalog row"


def test_rainfall_value_period_and_unit_are_separate():
    """Intensity must never be inferable by mixing a value with the wrong window."""
    events = _verified()
    with_rain = [r for r in events.values() if (r.get("rainfall_value") or "").strip()]
    assert with_rain, "no rainfall figures at all"
    for r in with_rain:
        assert r["rainfall_period"], f"{r['event_id']} has a value but no period"
        assert r["rainfall_unit"] == "mm"
    # A 24-hour total must still be labelled 24h — never promoted to 1h.
    daily = [r for r in with_rain if r["rainfall_period"] == "24h"]
    for r in daily:
        assert not (r.get("rainfall_1h") or "").strip(), \
            f"{r['event_id']} carries a 24h total in the 1h column"
