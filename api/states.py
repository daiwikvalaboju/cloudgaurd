"""Canonical Indian state and union-territory names.

The event catalog stores two-letter codes (UK, JK, HP). Those are internal
identifiers — they must never reach the user interface. Everything the site
displays goes through `display_name()`.

One mapping, used by both the API and the frontend (js/states.js is generated
from this list by tests/test_api.py's consistency check, so the two cannot
drift apart).
"""

from __future__ import annotations

# Codes actually used by the catalog, mapped to their full display names.
STATE_DISPLAY_NAMES: dict[str, str] = {
    "AR": "Arunachal Pradesh",
    "AS": "Assam",
    "BR": "Bihar",
    "CG": "Chhattisgarh",
    "DL": "Delhi",
    "GA": "Goa",
    "HP": "Himachal Pradesh",
    "HR": "Haryana",
    "JH": "Jharkhand",
    "JK": "Jammu & Kashmir",
    "KA": "Karnataka",
    "KL": "Kerala",
    "LA": "Ladakh",
    "MH": "Maharashtra",
    "ML": "Meghalaya",
    "MP": "Madhya Pradesh",
    "NL": "Nagaland",
    "OD": "Odisha",
    "PB": "Punjab",
    "RJ": "Rajasthan",
    "SK": "Sikkim",
    "TN": "Tamil Nadu",
    "UK": "Uttarakhand",
    "WB": "West Bengal",
    # Remaining states/UTs, present so a future catalog entry is covered.
    "AP": "Andhra Pradesh",
    "GJ": "Gujarat",
    "MN": "Manipur",
    "MZ": "Mizoram",
    "TR": "Tripura",
    "TS": "Telangana",
    "UP": "Uttar Pradesh",
    "AN": "Andaman and Nicobar Islands",
    "CH": "Chandigarh",
    "DH": "Dadra and Nagar Haveli and Daman and Diu",
    "LD": "Lakshadweep",
    "PY": "Puducherry",
}

# Every state and union territory, in the order the filter dropdown lists them.
ALL_STATES: tuple[str, ...] = (
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chhattisgarh",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Odisha",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Tamil Nadu",
    "Telangana",
    "Tripura",
    "Uttar Pradesh",
    "Uttarakhand",
    "West Bengal",
)

ALL_UNION_TERRITORIES: tuple[str, ...] = (
    "Andaman and Nicobar Islands",
    "Chandigarh",
    "Dadra and Nagar Haveli and Daman and Diu",
    "Delhi",
    "Jammu & Kashmir",
    "Ladakh",
    "Lakshadweep",
    "Puducherry",
)

# Reverse lookup so a full name coming from the geocoder resolves back to a code.
_BY_NAME = {name.lower(): code for code, name in STATE_DISPLAY_NAMES.items()}
# Nominatim spells these differently from our canonical display names.
_BY_NAME.update({
    "jammu and kashmir": "JK",
    "nct of delhi": "DL",
    "national capital territory of delhi": "DL",
    "orissa": "OD",
    "pondicherry": "PY",
    "uttaranchal": "UK",
})


def display_name(state: str | None) -> str | None:
    """Full display name for a state code, or the input if already a full name.

    Returns None for empty input so callers can decide how to render a gap
    rather than being handed a misleading placeholder.
    """
    if not state:
        return None
    key = state.strip()
    if not key:
        return None
    if key.upper() in STATE_DISPLAY_NAMES:
        return STATE_DISPLAY_NAMES[key.upper()]
    # Already a full name (possibly in a variant spelling) -- normalise it.
    code = _BY_NAME.get(key.lower())
    if code:
        return STATE_DISPLAY_NAMES[code]
    return key


def code_for(name: str | None) -> str | None:
    """Two-letter code for a full state name, if we know one."""
    if not name:
        return None
    return _BY_NAME.get(name.strip().lower())
