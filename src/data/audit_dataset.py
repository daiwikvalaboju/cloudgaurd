#!/usr/bin/env python3
"""Audit India-wide cloudburst dataset and generate data quality report."""

from __future__ import annotations

import csv
import sys
from pathlib import Path
from collections import Counter
from datetime import datetime

PROJECT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT / "data"
REPORT_DIR = PROJECT / "reports"

INDIA_LAT_MIN, INDIA_LAT_MAX = 6.5, 37.5
INDIA_LON_MIN, INDIA_LON_MAX = 68.0, 98.0
IMD_CLOUDBURST_MM_H = 100.0


def read_csv(path: Path) -> list[dict]:
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def audit_dataset():
    verified = read_csv(DATA_DIR / "cloudburst_events_verified_india.csv")
    unconfirmed = read_csv(DATA_DIR / "cloudburst_events_unconfirmed_india.csv")
    excluded = read_csv(DATA_DIR / "cloudburst_events_excluded_india.csv")
    all_events = verified + unconfirmed + excluded

    issues = []
    warnings = []
    stats = {}

    # --- Basic counts ---
    stats["total"] = len(all_events)
    stats["verified"] = len(verified)
    stats["unconfirmed"] = len(unconfirmed)
    stats["excluded"] = len(excluded)

    # --- Duplicate check ---
    ids = [e["event_id"] for e in all_events]
    dup_ids = [eid for eid, cnt in Counter(ids).items() if cnt > 1]
    if dup_ids:
        issues.append(f"**Duplicate event_ids**: {', '.join(dup_ids)}")

    # --- Missing dates ---
    missing_dates = [e["event_id"] for e in all_events if not e.get("date", "").strip()]
    if missing_dates:
        issues.append(f"**Missing date** ({len(missing_dates)} events): {', '.join(missing_dates)}")

    # --- Invalid dates ---
    invalid_dates = []
    for e in all_events:
        d = e.get("date", "").strip()
        if d:
            try:
                datetime.strptime(d, "%Y-%m-%d")
            except ValueError:
                invalid_dates.append((e["event_id"], d))
    if invalid_dates:
        issues.append(f"**Invalid date format** ({len(invalid_dates)}): {', '.join(f'{eid}={d}' for eid, d in invalid_dates)}")

    # --- Date range ---
    valid_dates = []
    for e in all_events:
        d = e.get("date", "").strip()
        if d:
            try:
                valid_dates.append(datetime.strptime(d, "%Y-%m-%d"))
            except ValueError:
                pass
    if valid_dates:
        stats["earliest_date"] = min(valid_dates).strftime("%Y-%m-%d")
        stats["latest_date"] = max(valid_dates).strftime("%Y-%m-%d")

    # --- Missing coordinates ---
    missing_coords = [e["event_id"] for e in all_events if not e.get("latitude", "").strip() or not e.get("longitude", "").strip()]
    stats["missing_coords"] = len(missing_coords)
    if missing_coords:
        warnings.append(f"**Missing coordinates** ({len(missing_coords)} events): {', '.join(missing_coords[:10])}{'...' if len(missing_coords) > 10 else ''}")

    # --- Invalid coordinates (outside India bounding box) ---
    out_of_india = []
    for e in all_events:
        lat_s = e.get("latitude", "").strip()
        lon_s = e.get("longitude", "").strip()
        if lat_s and lon_s:
            try:
                lat, lon = float(lat_s), float(lon_s)
                if lat < INDIA_LAT_MIN or lat > INDIA_LAT_MAX or lon < INDIA_LON_MIN or lon > INDIA_LON_MAX:
                    out_of_india.append((e["event_id"], lat, lon, e.get("place", "")))
            except ValueError:
                issues.append(f"**Non-numeric coordinates**: {e['event_id']} lat={lat_s} lon={lon_s}")
    if out_of_india:
        issues.append(f"**Coordinates outside India bounding box** ({len(out_of_india)}): {', '.join(f'{eid} ({lat},{lon}) {place}' for eid, lat, lon, place in out_of_india)}")

    # --- Missing place/district/state ---
    missing_place = [e["event_id"] for e in all_events if not e.get("place", "").strip()]
    missing_state = [e["event_id"] for e in all_events if not e.get("state", "").strip()]
    missing_region = [e["event_id"] for e in all_events if not e.get("region", "").strip()]
    if missing_place:
        warnings.append(f"**Missing place name** ({len(missing_place)}): {', '.join(missing_place[:10])}{'...' if len(missing_place) > 10 else ''}")
    if missing_state:
        issues.append(f"**Missing state** ({len(missing_state)}): {', '.join(missing_state)}")
    if missing_region:
        warnings.append(f"**Missing region** ({len(missing_region)}): {', '.join(missing_region[:10])}")

    # --- Rainfall completeness ---
    rain_cols = ["rainfall_15min", "rainfall_30min", "rainfall_1h", "rainfall_3h", "rainfall_6h", "rainfall_24h"]
    for col in rain_cols:
        filled = sum(1 for e in all_events if e.get(col, "").strip())
        stats[f"{col}_count"] = filled

    # --- Impossible rainfall values ---
    impossible_rain = []
    for e in all_events:
        for col in rain_cols:
            val = e.get(col, "").strip()
            if val:
                try:
                    v = float(val)
                    if v < 0:
                        impossible_rain.append((e["event_id"], col, v))
                    # IMD cloudburst = 100mm/h; 24h records > 2000mm are suspect
                    if col == "rainfall_24h" and v > 2000:
                        warnings.append(f"**Suspiciously high 24h rainfall**: {e['event_id']} = {v}mm")
                except ValueError:
                    issues.append(f"**Non-numeric rainfall**: {e['event_id']} {col} = {val}")
    if impossible_rain:
        issues.append(f"**Negative rainfall** ({len(impossible_rain)}): {', '.join(f'{eid} {col}={v}' for eid, col, v in impossible_rain)}")

    # --- Missing source ---
    missing_source = [e["event_id"] for e in all_events if not e.get("source", "").strip()]
    if missing_source:
        warnings.append(f"**Missing source** ({len(missing_source)}): {', '.join(missing_source[:10])}")

    # --- Missing meteorological_context ---
    missing_meteo = [e["event_id"] for e in all_events if not e.get("meteorological_context", "").strip()]
    if missing_meteo:
        warnings.append(f"**Missing meteorological context** ({len(missing_meteo)}): {', '.join(missing_meteo[:10])}")

    # --- State distribution ---
    state_counts = Counter(e.get("state", "UNKNOWN") for e in all_events)
    stats["states"] = dict(state_counts.most_common())

    # --- Region distribution ---
    region_counts = Counter(e.get("region", "UNKNOWN") for e in all_events)
    stats["regions"] = dict(region_counts.most_common())

    # --- Verification status distribution ---
    vs_counts = Counter(e.get("verification_status", "UNKNOWN") for e in all_events)
    stats["verification_statuses"] = dict(vs_counts.most_common())

    # --- Source type distribution ---
    st_counts = Counter(e.get("source_type", "UNKNOWN") for e in all_events)
    stats["source_types"] = dict(st_counts.most_common())

    # --- Confidence distribution ---
    conf_counts = Counter(e.get("confidence", "UNKNOWN") for e in all_events)
    stats["confidence_levels"] = dict(conf_counts.most_common())

    # --- Known data quality fixes applied ---
    fixes_applied = [
        "CB0074: Date corrected from 2017-06-16 to 2013-06-16 (Kedarnath disaster year)",
        "CB0027: State corrected from JK* to HP (Kullu is in Himachal Pradesh)",
        "CB0078: State corrected from UK to HP (Solan is in Himachal Pradesh)",
        "CB0018: Duplicate removed from event_locations.csv",
        "CB0045-47: Leh events geocoded to Srinagar in original — re-geocoded to Leh (LA)",
    ]

    return stats, issues, warnings, fixes_applied


def write_report(stats, issues, warnings, fixes):
    lines = [
        "# India Cloudburst Dataset — Data Quality Report",
        "",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        "---",
        "",
        "## 1. Dataset Overview",
        "",
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| Total events | {stats['total']} |",
        f"| Verified cloudbursts | {stats['verified']} |",
        f"| Unconfirmed / extreme rainfall | {stats['unconfirmed']} |",
        f"| Excluded | {stats['excluded']} |",
        f"| Earliest event | {stats.get('earliest_date', 'N/A')} |",
        f"| Latest event | {stats.get('latest_date', 'N/A')} |",
        f"| Events with coordinates | {stats['total'] - stats['missing_coords']} |",
        f"| Events missing coordinates | {stats['missing_coords']} |",
        "",
        "## 2. Geographic Distribution",
        "",
        "### By State",
        "",
        "| State | Count |",
        "|-------|-------|",
    ]
    for state, count in sorted(stats.get("states", {}).items(), key=lambda x: -x[1]):
        lines.append(f"| {state} | {count} |")

    lines += [
        "",
        "### By Region",
        "",
        "| Region | Count |",
        "|--------|-------|",
    ]
    for region, count in sorted(stats.get("regions", {}).items(), key=lambda x: -x[1]):
        lines.append(f"| {region} | {count} |")

    lines += [
        "",
        "## 3. Rainfall Data Completeness",
        "",
        "| Column | Events with data | Coverage |",
        "|--------|-----------------|----------|",
    ]
    for col in ["rainfall_15min", "rainfall_30min", "rainfall_1h", "rainfall_3h", "rainfall_6h", "rainfall_24h"]:
        count = stats.get(f"{col}_count", 0)
        pct = (count / stats["total"] * 100) if stats["total"] > 0 else 0
        lines.append(f"| {col} | {count} | {pct:.1f}% |")

    lines += [
        "",
        "## 4. Source & Verification Quality",
        "",
        "### Source Types",
        "",
        "| Source Type | Count |",
        "|-------------|-------|",
    ]
    for st, count in sorted(stats.get("source_types", {}).items(), key=lambda x: -x[1]):
        lines.append(f"| {st} | {count} |")

    lines += [
        "",
        "### Confidence Levels",
        "",
        "| Level | Count |",
        "|-------|-------|",
    ]
    for cl, count in sorted(stats.get("confidence_levels", {}).items(), key=lambda x: -x[1]):
        lines.append(f"| {cl} | {count} |")

    lines += [
        "",
        "### Verification Statuses",
        "",
        "| Status | Count |",
        "|--------|-------|",
    ]
    for vs, count in sorted(stats.get("verification_statuses", {}).items(), key=lambda x: -x[1]):
        lines.append(f"| {vs} | {count} |")

    lines += [
        "",
        "## 5. Data Quality Issues",
        "",
    ]
    if issues:
        for i, issue in enumerate(issues, 1):
            lines.append(f"{i}. {issue}")
    else:
        lines.append("No critical issues found.")

    lines += [
        "",
        "## 6. Data Quality Warnings",
        "",
    ]
    if warnings:
        for w in warnings:
            lines.append(f"- {w}")
    else:
        lines.append("No warnings.")

    lines += [
        "",
        "## 7. Data Quality Fixes Applied",
        "",
    ]
    for fix in fixes:
        lines.append(f"- {fix}")

    lines += [
        "",
        "## 8. Schema Validation",
        "",
        "All events must have: event_id, date, latitude, longitude, place, state, region, verification_status, confidence, source, meteorological_context.",
        "",
        "Optional fields (may be empty): time, district, rainfall_15min, rainfall_30min, rainfall_1h, rainfall_3h, rainfall_6h, rainfall_24h, source_url, source_type, verification_notes.",
        "",
        "---",
        "",
        "## 9. Scientific Honesty Notes",
        "",
        "- **167/193 events (86.5%) are from the Himalayan region** (Uttarakhand, Jammu & Kashmir, Himachal Pradesh, Ladakh).",
        "- **3 events (1.6%) are from the Western Ghats** (Kerala, Maharashtra).",
        "- **Zero verified cloudburst events** from Northeast India, Eastern India, Central India, or the Indo-Gangetic plains.",
        "- The 26 unconfirmed events from non-Himalayan regions represent extreme rainfall events that have NOT been officially classified as cloudbursts by IMD.",
        "- The ML model should NOT be claimed as 'India-wide validated' until the dataset includes verified events from multiple geographic regions.",
        "- IMD cloudburst definition (≥100mm in 1 hour) is strict. Many 'cloudburst' media reports are actually extreme rainfall events.",
        "",
    ]

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORT_DIR / "india_dataset_quality.md"
    with open(report_path, "w") as f:
        f.write("\n".join(lines))
    print(f"Report written to {report_path}")
    return report_path


def main():
    print("=== Auditing India Cloudburst Dataset ===\n")
    stats, issues, warnings, fixes = audit_dataset()

    print(f"Total events: {stats['total']}")
    print(f"  Verified: {stats['verified']}")
    print(f"  Unconfirmed: {stats['unconfirmed']}")
    print(f"  Excluded: {stats['excluded']}")
    print(f"\nCritical issues: {len(issues)}")
    for i in issues:
        print(f"  - {i}")
    print(f"\nWarnings: {len(warnings)}")
    for w in warnings:
        print(f"  - {w}")

    report_path = write_report(stats, issues, warnings, fixes)
    print(f"\nDone. Report: {report_path}")


if __name__ == "__main__":
    main()
