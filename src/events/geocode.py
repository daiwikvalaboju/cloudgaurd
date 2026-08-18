from __future__ import annotations

import re
import time
from pathlib import Path

import pandas as pd
import requests

from src.config import EVENTS_DIR, USER_AGENT

NOMINATIM = "https://nominatim.openstreetmap.org/search"
# Generous IHR bounding box: Uttarakhand, Himachal, J&K (and spillover Nepal border).
IHR_BBOX = {"lat_min": 28.0, "lat_max": 36.5, "lon_min": 72.5, "lon_max": 81.5}

STATE_QUERY = {"UK": "Uttarakhand", "HP": "Himachal Pradesh", "JK": "Jammu and Kashmir",
               "JK*": "Jammu and Kashmir"}

KNOWN_DISTRICTS = [
    "Chamoli", "Rudraprayag", "Uttarkashi", "Pithoragarh", "Pauri", "Bageshwar",
    "Nainital", "Tehri", "Almora", "Dehradun", "Haridwar", "Joshimath",
    "Kullu", "Mandi", "Shimla", "Kangra", "Kinnaur", "Chamba", "Sirmaur",
    "Bilaspur", "Solan", "Anantnag", "Kulgam", "Ganderbal", "Baramulla",
    "Bandipora", "Shopian", "Doda", "Kishtwar", "Ramban", "Reasi", "Udhampur",
    "Samba", "Kathua", "Rajouri", "Poonch", "Kupwara", "Budgam", "Pulwama",
    "Srinagar", "Badgam", "Ladakh", "Leh", "Kargil",
]


def find_district(text: str) -> str | None:
    """Return the first known district name found in text (case-insensitive)."""
    for d in KNOWN_DISTRICTS:
        if re.search(rf"\b{d}", text, re.IGNORECASE):
            return d
    return None


def nominatim(query: str, session: requests.Session, limit: int = 5) -> list[dict]:
    try:
        r = session.get(
            NOMINATIM,
            params={"q": query, "format": "jsonv2", "limit": limit, "addressdetails": 0,
                    "countrycodes": "in"},
            headers={"User-Agent": USER_AGENT},
            timeout=30,
        )
        if r.status_code != 200:
            print(f"   [nominatim {r.status_code}] {query}", flush=True)
            return []
        return r.json()
    except Exception as e:
        print(f"   [nominatim error] {query}: {type(e).__name__} {e}", flush=True)
        return []


def in_ihr(lat: float, lon: float) -> bool:
    return (IHR_BBOX["lat_min"] <= lat <= IHR_BBOX["lat_max"]
            and IHR_BBOX["lon_min"] <= lon <= IHR_BBOX["lon_max"])


def score_hit(hit: dict, expected_district: str | None) -> float:
    name = hit.get("display_name", "")
    s = 0.0
    if in_ihr(float(hit["lat"]), float(hit["lon"])):
        s += 1.0
    if expected_district and re.search(rf"\b{expected_district}", name, re.IGNORECASE):
        s += 3.0
    if expected_district:
        actual = find_district(name)
        if actual and actual.lower() != expected_district.lower():
            s -= 4.0  # in a different district -> strongly reject
    return s


def strip_district(loc: str) -> str:
    return re.split(r"[,]+\s*", loc)[0]


def main() -> None:
    events = pd.read_csv(EVENTS_DIR / "master_events.csv")
    out_path = EVENTS_DIR / "event_locations.csv"
    if out_path.exists():
        done = pd.read_csv(out_path)
        done_keys = set(zip(done["event_id"], done["location"]))
    else:
        done, done_keys = pd.DataFrame(), set()

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    rows = list(done.to_dict("records"))
    for _, ev in events.iterrows():
        key = (ev["event_id"], ev["location"])
        if key in done_keys:
            continue
        loc, state = ev["location"], ev["state"]
        state_name = STATE_QUERY.get(state, "")
        expected = find_district(loc)
        first_part = strip_district(loc)
        queries = [
            f"{loc}, {state_name}, India",
            f"{first_part}, {state_name}, India",
            f"{loc}, India",
            f"{first_part}, India",
        ]
        best, best_query = None, None
        for q in queries:
            hits = nominatim(q, session)
            time.sleep(1.05)
            if not hits:
                continue
            scored = [(score_hit(h, expected), h) for h in hits if in_ihr(float(h["lat"]), float(h["lon"]))]
            if scored:
                best = max(scored, key=lambda x: x[0])[1]
                best_query = q
                break
            print(f"   ! {q} -> hits outside IHR", flush=True)
            break
        if best is not None:
            s = score_hit(best, expected)
            source = "nominatim" if s >= 3.0 else "nominatim_low_confidence"
            rows.append({
                "event_id": ev["event_id"], "location": loc, "state": state,
                "date": ev["date"], "lat": float(best["lat"]), "lon": float(best["lon"]),
                "coord_source": source, "geocode_query": best_query, "osm_name": best["display_name"],
            })
            flag = "" if source == "nominatim" else "  <-- LOW CONFIDENCE"
            print(f"   OK  {ev['event_id']} {loc[:40]:<42} -> {best['display_name'][:60]}{flag}", flush=True)
        else:
            rows.append({
                "event_id": ev["event_id"], "location": loc, "state": state,
                "date": ev["date"], "lat": None, "lon": None,
                "coord_source": "unresolved", "geocode_query": loc, "osm_name": None,
            })
            print(f"   !!! UNRESOLVED: {loc}", flush=True)
        pd.DataFrame(rows).to_csv(out_path, index=False)

    new = pd.DataFrame(rows)
    print(f"\nWrote {out_path}  ({len(new)} rows)", flush=True)
    print(new["coord_source"].value_counts().to_string(), flush=True)


if __name__ == "__main__":
    main()
