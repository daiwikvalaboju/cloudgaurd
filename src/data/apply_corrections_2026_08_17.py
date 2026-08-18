"""Label, date and geographic corrections to the India cloudburst catalog.

Run once:  python -m src.data.apply_corrections_2026_08_17

Every change below is traceable to primary evidence held in the repository —
`data/raw/pareta_events_raw.md`, the verbatim transcription of Table 1 of

    Pareta & Pareta (2025), "…cloudburst events in the Himalayan region",
    Natural Hazards 121:9161-9193, DOI 10.1007/s11069-025-07173-8
    Table 1: "Historical cloudburst events in the Himalayas regions (1970-2024)"

No source is invented. Where the evidence does not support a label, the label
is weakened rather than the evidence stretched to fit it.
"""

from __future__ import annotations

import json
import re

import pandas as pd

from src.config import DATA_DIR, EVENTS_DIR

PARETA_CITATION = ("Pareta & Pareta (2025), Natural Hazards 121:9161-9193, "
                   "Table 1, S.No {no}")
PARETA_DOI = "https://doi.org/10.1007/s11069-025-07173-8"

# --- 1. Year transcription errors -------------------------------------------
# The extraction that produced master_events.csv mangled the year on four rows.
# The source table text is quoted verbatim; the corrected date follows from it.
DATE_FIXES = {
    "CB0074": ("2017-06-16", "2013-06-16", 29, "June 16-17 2013"),
    "CB0100": ("2020-07-19", "2018-07-19", 57, "Jul 19-20 2018"),
    "CB0042": ("2008-09-07", "2019-09-07", 67, "Sep 7-8 2019"),
    "CB0106": ("2020-08-19", "2022-08-19", 96, "Aug 19-20 2022"),
}

# --- 2. Ladakh coordinates ---------------------------------------------------
# CB0045/46/47 are recorded at 34.0844, 74.8233 — Srinagar, ~230 km from Leh.
# Leh town, as used by the independently sourced CB0147/48/49, is 34.15, 77.58.
LEH_LAT, LEH_LON = 34.15, 77.58

# --- 3. Duplicate ------------------------------------------------------------
# CB0046 and CB0147 are the same 2010-08-06 Leh cloudburst. CB0147 is retained:
# peer-reviewed with a DOI, correct coordinates, and a measured 355 mm/1 h.
DUPLICATE_RETIRE, DUPLICATE_KEEP = "CB0046", "CB0147"


def pareta_rows() -> dict[int, dict]:
    rows = {}
    for line in open(DATA_DIR / "raw" / "pareta_events_raw.md"):
        m = re.match(r"^(\d+) \| ([^|]+) \| ([^|]+) \| ([^|]+) \| ([^|]*) \|(.*)$", line.strip())
        if m:
            rows[int(m.group(1))] = {
                "date_str": m.group(2).strip(), "location": m.group(3).strip(),
                "state": m.group(4).strip(), "deaths": m.group(5).strip(),
                "reference": m.group(6).strip(),
            }
    return rows


def main() -> None:
    log: list[dict] = []
    table = pareta_rows()
    raw_json = {r["source_no"]: r for r in json.load(open(DATA_DIR / "raw" / "pareta_events.json"))}

    verified = pd.read_csv(DATA_DIR / "cloudburst_events_verified_india.csv")
    master = pd.read_csv(EVENTS_DIR / "master_events.csv")
    sources = pd.read_csv(DATA_DIR / "sources.csv")

    def record(event_id, field, old, new, reason, evidence):
        log.append({"event_id": event_id, "field": field, "old": old, "new": new,
                    "reason": reason, "evidence": evidence})

    # ---- Date corrections, applied to catalog AND to the build input --------
    for eid, (old, new, no, quoted) in DATE_FIXES.items():
        evidence = f'{PARETA_CITATION.format(no=no)}: "{quoted}"'
        for frame, name in ((verified, "catalog"), (master, "master_events.csv")):
            row = frame.event_id == eid
            if row.any() and str(frame.loc[row, "date"].iloc[0]) != new:
                record(eid, f"date ({name})", frame.loc[row, "date"].iloc[0], new,
                       "year mis-transcribed from the source table", evidence)
                frame.loc[row, "date"] = new

    # ---- Ladakh coordinates -------------------------------------------------
    for eid in ("CB0045", "CB0047"):
        row = verified.event_id == eid
        old = f"{verified.loc[row, 'latitude'].iloc[0]:.4f}, {verified.loc[row, 'longitude'].iloc[0]:.4f}"
        record(eid, "latitude/longitude", old, f"{LEH_LAT}, {LEH_LON}",
               "recorded at Srinagar though the event is Leh, Ladakh",
               "place field states 'Leh, Ladakh'; matches CB0147/48/49 Leh coordinates")
        verified.loc[row, "latitude"] = LEH_LAT
        verified.loc[row, "longitude"] = LEH_LON

    # CB0045 carries a dating caveat recorded by the source itself.
    row = verified.event_id == "CB0045"
    verified.loc[row, "confidence"] = "low"
    verified.loc[row, "verification_notes"] = (
        "Pareta & Pareta (2025) Table 1 S.No 21 annotates this row: 'actual Leh "
        "cloudburst was Aug 4-6 2010'. The 2010-07-28 date is disputed by the "
        "source that supplies it; retained with low confidence."
    )
    record("CB0045", "confidence", "high", "low",
           "source annotates its own date as wrong",
           "Pareta & Pareta (2025) Table 1, S.No 21 note")

    # ---- Duplicate merge ----------------------------------------------------
    dup = verified[verified.event_id == DUPLICATE_RETIRE]
    if len(dup):
        keep = verified.event_id == DUPLICATE_KEEP
        merged_note = (
            f"Merged from {DUPLICATE_RETIRE} (2010-08-06 'Leh, Ladakh', source "
            f"Bhan et al. 2015), which recorded the same physical event. "
            f"{DUPLICATE_KEEP} retained: peer-reviewed with DOI, correct Leh "
            f"coordinates and a measured 355 mm/1 h. Provenance of both preserved."
        )
        prior = str(verified.loc[keep, "verification_notes"].iloc[0] or "")
        verified.loc[keep, "verification_notes"] = (prior + " | " + merged_note).strip(" |")
        verified.loc[keep, "source"] = (
            str(verified.loc[keep, "source"].iloc[0]) + "; Bhan et al. 2015")
        verified = verified[verified.event_id != DUPLICATE_RETIRE]
        sources = sources[sources.event_id != DUPLICATE_RETIRE]
        record(DUPLICATE_RETIRE, "record", "present", "merged into " + DUPLICATE_KEEP,
               "same date, same town, same physical event",
               "both describe the 2010-08-06 Leh cloudburst")

    # ---- CB0054 / CB0074 relationship --------------------------------------
    row = verified.event_id == "CB0074"
    if row.any():
        verified.loc[row, "verification_notes"] = (
            "Locality-level record (Kedarnath & Rambara) of the same physical "
            "episode as CB0054, which Pareta/Khanduri log as the statewide "
            "Uttarakhand event of 16-17 June 2013. Same date and same episode at "
            "two granularities — must not be counted as two events. Both fall "
            "outside the 2017-2024 modelling window."
        )
        record("CB0074", "verification_notes", "-", "linked to CB0054",
               "same date and same June 2013 Uttarakhand episode; CB0054 is the "
               "statewide aggregate containing this locality",
               "Pareta Table 1 S.No 29 (Kedarnath & Rambara, 16-17 June 2013); "
               "CB0054 from Khanduri (2020) / NIDM 2014")

    # ---- Source restoration for pareta-only events -------------------------
    # The migration kept only master_events.csv's `reference` column and dropped
    # `source_papers`, so events whose Pareta row cites nothing upstream lost all
    # provenance. The catalog row itself is the provenance and is restored here.
    # Match on date AND location. Place names repeat heavily in this catalog
    # ("Chamoli" appears a dozen times), so matching on either alone silently
    # attributes an event to the wrong table row.
    by_key: dict[tuple[str, str], tuple[int, dict]] = {}
    for no, r in table.items():
        iso = raw_json.get(no, {}).get("date_iso")
        # Apply the same year corrections to the lookup keys, so a corrected
        # event still matches the row it came from.
        for eid, (old, new, fix_no, _q) in DATE_FIXES.items():
            if no == fix_no:
                iso = new
        if iso:
            by_key[(iso, r["location"].strip().lower())] = (no, r)

    restored = downgraded = unmatched = 0
    for idx, row in verified.iterrows():
        has_source = pd.notna(row.get("source")) and str(row.get("source")).strip()
        if has_source:
            continue
        key = (str(row["date"]), str(row["place"]).strip().lower())
        match = by_key.get(key)
        if not match:
            unmatched += 1
            continue
        no, r = match
        verified.at[idx, "source"] = PARETA_CITATION.format(no=no)
        verified.at[idx, "source_url"] = PARETA_DOI
        verified.at[idx, "source_type"] = "peer_reviewed_catalog"
        restored += 1
        # A row with no upstream citation and no death toll is a bare catalog
        # assertion. It stays VERIFIED_CLOUDBURST — the table is explicitly a
        # cloudburst catalog — but "high" confidence was never earned.
        # A reference consisting only of a parenthetical editorial note (e.g.
        # "(note: Solan is in HP, not UK - source error)") is not a citation.
        citation = r["reference"].strip()
        if citation.startswith("(") and citation.endswith(")"):
            citation = ""
        if not citation and r["deaths"] in ("-", ""):
            if verified.at[idx, "confidence"] == "high":
                verified.at[idx, "confidence"] = "medium"
                downgraded += 1
            verified.at[idx, "verification_notes"] = (
                f"Provenance recovered: {PARETA_CITATION.format(no=no)}. That row "
                f"gives no upstream citation and no casualty figure, so the event "
                f"rests on the catalog's own assertion alone; confidence reduced "
                f"to medium and no rainfall intensity is claimed."
            )
        record(row["event_id"], "source", "(empty)", PARETA_CITATION.format(no=no),
               "provenance lost in migration; recovered from the source table",
               f'Table 1 row {no}: "{r["date_str"]} | {r["location"]}"')

    # ---- Separate rainfall value / period / unit ---------------------------
    if "rainfall_value" not in verified.columns:
        cols = [("rainfall_15min", "15min"), ("rainfall_30min", "30min"),
                ("rainfall_1h", "1h"), ("rainfall_3h", "3h"),
                ("rainfall_6h", "6h"), ("rainfall_24h", "24h")]
        values, periods, units = [], [], []
        for _, r in verified.iterrows():
            v = p = None
            for col, period in cols:            # most specific window first
                if pd.notna(r.get(col)):
                    v, p = r[col], period
                    break
            values.append(v)
            periods.append(p)
            units.append("mm" if v is not None else None)
        verified["rainfall_value"] = values
        verified["rainfall_period"] = periods
        verified["rainfall_unit"] = units

    # ---- Write --------------------------------------------------------------
    verified.to_csv(DATA_DIR / "cloudburst_events_verified_india.csv", index=False)
    master.to_csv(EVENTS_DIR / "master_events.csv", index=False)

    # Mirror restored provenance into sources.csv.
    for entry in log:
        if entry["field"] != "source":
            continue
        r = sources.event_id == entry["event_id"]
        if r.any():
            sources.loc[r, ["source_organization", "source_title"]] = entry["new"]
            sources.loc[r, "source_url"] = PARETA_DOI
    sources.to_csv(DATA_DIR / "sources.csv", index=False)

    pd.DataFrame(log).to_csv(DATA_DIR / "corrections_2026_08_17.csv", index=False)
    print(f"date corrections     : {sum(1 for e in log if e['field'].startswith('date'))}")
    print(f"coordinate fixes     : {sum(1 for e in log if 'latitude' in e['field'])}")
    print(f"sources restored     : {restored}")
    print(f"confidence downgraded: {downgraded}")
    print(f"records merged       : {sum(1 for e in log if e['field'] == 'record')}")
    print(f"unmatched (no source): {unmatched}")
    print(f"total log entries    : {len(log)}  -> data/corrections_2026_08_17.csv")


if __name__ == "__main__":
    main()
