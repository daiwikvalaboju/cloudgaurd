from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import pandas as pd

from src.config import RAW_DIR, EVENTS_DIR

MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}

# Manual review: Khanduri row no -> Pareta source_no(s) that are the SAME event.
# Each pairing was individually verified against the damage/impact text and
# cross-references in both papers (see report in docs/event-merge-notes.md).
MANUAL_MATCH = {
    1: [1],      # Ganai/Chamoli == Belakuchi, Alaknanda Valley (200 killed, Joshi & Kumar 2006)
    4: [2],      # Saikot == Saikot-Chamoli (3 killed)
    5: [3],      # Kuntha == Kuntha-Rudraprayag (39 killed)
    6: [4],      # Sirwari == Sirwari-Rudraprayag (13 killed)
    8: [5],      # Mandakhal Chennil == Mandakhal Chennil-Pauri Garhwal
    9: [6],      # Karmi/Kapkot == Karmi-Kapkote Bageshwar (25 killed; 1-day date diff 23 vs 22 Jul 1983)
    10: [7],     # Nilkanth == Nilkanth-Puri Garhwal (100 killed)
    11: [8],     # Dewar Khadora & Gangolgoan == Dewar Khadora, Gangolgaon, Chamoli
    12: [9],     # Khankrakhet hill, Gadni == Gadni, Chamoli
    14: [10],    # Bhintai == Bhintai-Pauri Garhwal (13 killed)
    15: [11],    # Berinaga == Berinaga Pithoragarh (18 killed)
    17: [13],    # Bhenti-Paundar, Okhimath tehsil == Okhimath-Rudraprayag (103 killed;
                 #   same death toll, tehsil and damage text; date range 11-19 Aug 1998
                 #   comes from Khanduri since Pareta gives no date for #13)
    18: [14],    # Malpa == Malpa, Kali Valley, Pithoragarh (221 killed, 1998)
    21: [16],    # Gona, Tehri == Gona, Tehri (7 killed)
    40: [27],    # Okhimath == Ukhimath, Rudraprayag (69 killed, 2012)
    42: [42, 43],# Kemra+Siliara == P42 Kemra + P43 Siliara, Kothiara, Tehri (2016)
    43: [44],    # Didihat/Bastari/Naulra == Pithoragarh and Chamoli (2016-07-01)
    45: [50],    # Mangti & Malpa, Dharachula == Pithoragarh (2017-08-14)
    46: [56],    # Yamnotri == Uttarkashi (2018-07-17)
    49: [63],    # Mori tehsil == Tikochi, Makudi, Arakot, Uttarkashi (2019-08-18)
}

# Khanduri rows deliberately NOT merged (different event, or pareta row is a
# different/uncertain location despite nearby date):
# 2,3,7,13,16,17,19,20,22-39,41,44,47,48,50 -- kept as khanduri-only.


def parse_khanduri_date(date_str: str) -> dict:
    s = date_str.strip().lower()
    m = re.search(r"(\d{4})", s)
    if not m:
        return {"start": None, "end": None, "precision": "unknown", "raw": date_str}
    year = int(m.group(1))
    mm = next((n for name, n in MONTHS.items() if name in s), None)
    days = re.findall(r"\b(\d{1,2})\b", s)
    if not days or not mm:
        return {"start": date(year, mm or 1, 1), "end": None,
                "precision": "month" if mm else "year", "raw": date_str}
    dd = [int(d) for d in days]
    if len(dd) == 1:
        return {"start": date(year, mm, dd[0]), "end": None, "precision": "day", "raw": date_str}
    return {"start": date(year, mm, dd[0]), "end": date(year, mm, dd[1]),
            "precision": "day_range", "raw": date_str}


def main() -> None:
    pareta = json.loads((RAW_DIR / "pareta_events.json").read_text())
    khanduri = json.loads((RAW_DIR / "khanduri_events.json").read_text())
    pareta_by_no = {int(p["source_no"]): p for p in pareta}

    rows: list[dict] = []
    matched_pareta: set[int] = set()
    merge_notes: list[str] = []

    for k in khanduri:
        kd = parse_khanduri_date(k["date"])
        targets = MANUAL_MATCH.get(k["no"])
        if not targets:
            rows.append({
                "date": kd["start"].isoformat() if kd["start"] else None,
                "date_end": kd["end"].isoformat() if kd["end"] else None,
                "date_precision": kd["precision"],
                "location": k["location"],
                "state": "UK",
                "deaths": None,
                "reference": "; ".join(k["references"]),
                "source_papers": "khanduri_2020",
                "match_info": "khanduri-only",
            })
            continue
        for pno in targets:
            p = pareta_by_no[pno]
            matched_pareta.add(pno)
            # Pareta date may be missing for an event we can date from Khanduri.
            event_date = p["date_iso"] or (kd["start"].isoformat() if kd["start"] else None)
            rows.append({
                "date": event_date,
                "date_end": kd["end"].isoformat() if kd["end"] else None,
                "date_precision": kd["precision"] if kd["end"] else "day",
                "location": p["location"],
                "state": p["state"],
                "deaths": p["deaths"],
                "reference": p["reference"] + (f"; {'; '.join(k['references'])}" if k["references"] else ""),
                "source_papers": "pareta_2025; khanduri_2020",
                "match_info": f"merged khanduri#{k['no']}",
            })
            if event_date[:7] != (kd["start"].isoformat() if kd["start"] else "")[:7]:
                merge_notes.append(f"date-diff khanduri#{k['no']} {k['date']} vs pareta {p['date_iso']}")

    for p in pareta:
        if int(p["source_no"]) not in matched_pareta:
            rows.append({
                "date": p["date_iso"],
                "date_end": None,
                "date_precision": "day",
                "location": p["location"],
                "state": p["state"],
                "deaths": p["deaths"],
                "reference": p["reference"],
                "source_papers": "pareta_2025",
                "match_info": "pareta-only",
            })

    df = pd.DataFrame(rows)
    df = df.sort_values(["date", "location"]).reset_index(drop=True)
    df["event_id"] = [f"CB{i:04d}" for i in range(1, len(df) + 1)]

    out = EVENTS_DIR / "master_events.csv"
    df.to_csv(out, index=False)
    print(f"Wrote {out}  ({len(df)} rows)")
    print("\n-- source composition --")
    print(df["match_info"].str.replace(r"merged khanduri#\d+", "merged", regex=True).value_counts().to_string())
    print("\n-- date precision --")
    print(df["date_precision"].value_counts().to_string())
    print("\n-- by state --")
    print(df["state"].fillna("NA").value_counts().to_string())
    print("\n-- merged count / date-diff notes --")
    print(f"merged rows: {(df['match_info'].str.startswith('merged')).sum()}")
    for n in merge_notes:
        print("  ", n)
    print(f"\nunique dates: {df['date'].nunique()} | unique year-month: {df['date'].str[:7].nunique()}")
    print(f"year range: {df['date'].min()} -> {df['date'].max()}")


if __name__ == "__main__":
    main()
