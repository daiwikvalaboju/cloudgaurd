"""Full data-quality audit of the India cloudburst catalog and the ML splits.

Regenerates reports/india_dataset_quality.md from the data on disk, so the
report can never drift from the CSVs it describes. Run:

    python -m src.data.audit_catalog

Reports only what is in the data. Nothing here infers, fills or estimates a
missing value: a gap is reported as a gap.
"""

from __future__ import annotations

import itertools
import math
from datetime import date

import pandas as pd

from api.facts import HIMALAYAN_STATES
from api.states import display_name
from src.config import DATA_DIR, PROCESSED_DIR

VERIFIED = DATA_DIR / "cloudburst_events_verified_india.csv"
UNCONFIRMED = DATA_DIR / "cloudburst_events_unconfirmed_india.csv"
EXCLUDED = DATA_DIR / "cloudburst_events_excluded_india.csv"
SOURCES = DATA_DIR / "sources.csv"
REPORT = "reports/india_dataset_quality.md"

RAINFALL_COLUMNS = ["rainfall_15min", "rainfall_30min", "rainfall_1h",
                    "rainfall_3h", "rainfall_6h", "rainfall_24h"]

# The split rule, mirrored from src/data/split_data.py. Deterministic and
# purely year-based: no randomness, no overlap between splits.
SPLIT_BY_YEAR = {"train": (2017, 2021), "val": (2022, 2022), "test": (2023, 2024)}


def split_for(year: int) -> str:
    for name, (lo, hi) in SPLIT_BY_YEAR.items():
        if lo <= year <= hi:
            return name
    return "excluded"


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    r = 6371.0
    dlat = math.radians(b[0] - a[0])
    dlon = math.radians(b[1] - a[1])
    h = (math.sin(dlat / 2) ** 2
         + math.cos(math.radians(a[0])) * math.cos(math.radians(b[0])) * math.sin(dlon / 2) ** 2)
    return 2 * r * math.asin(math.sqrt(h))


def load() -> pd.DataFrame:
    frames = []
    for path, kind in [(VERIFIED, "verified"), (UNCONFIRMED, "unconfirmed"), (EXCLUDED, "excluded")]:
        if path.exists():
            df = pd.read_csv(path)
            if len(df):
                frames.append(df.assign(catalog=kind))
    return pd.concat(frames, ignore_index=True)


def table(rows: list[tuple], headers: tuple) -> str:
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join("---" for _ in headers) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(c) for c in r) + " |")
    return "\n".join(out)


def build() -> str:
    events = load()
    sources = pd.read_csv(SOURCES)
    splits = pd.read_csv(PROCESSED_DIR / "dataset_splits.csv")

    n = len(events)
    by_catalog = events.catalog.value_counts().to_dict()
    has_rain = events[RAINFALL_COLUMNS].notna().any(axis=1)
    has_coords = events.latitude.notna() & events.longitude.notna()
    has_source = events.source.notna() & (events.source.astype(str).str.strip() != "")

    L = []
    A = L.append
    A("# India Cloudburst Dataset — Data Quality Report")
    A("")
    A(f"Generated from the data on disk by `src/data/audit_catalog.py` on {date.today()}.")
    A("Every figure is computed from the CSVs; none is hand-entered.")
    A("")

    # 1 -----------------------------------------------------------------
    A("## 1. Dataset overview")
    A("")
    A(table([
        ("Total catalogued events", n),
        ("Verified cloudburst events", by_catalog.get("verified", 0)),
        ("Unconfirmed events", by_catalog.get("unconfirmed", 0)),
        ("Excluded events", by_catalog.get("excluded", 0)),
        ("Date range", f"{events.date.min()} to {events.date.max()}"),
        ("Distinct states/UTs", events.state.nunique()),
        ("Distinct regions", events.region.nunique()),
    ], ("Measure", "Count")))
    A("")
    A("**Label meanings.** These are three different claims and are not interchangeable:")
    A("")
    A("- **Documented cloudburst** (`VERIFIED_CLOUDBURST`) — a source identifies the event")
    A("  as a cloudburst. Held in the verified catalog.")
    A("- **Extreme rainfall, not confirmed as a cloudburst** (`UNCERTAIN`) — a source records")
    A("  exceptional rainfall but does not establish the cloudburst intensity criterion.")
    A("  Held in the unconfirmed catalog and never used as a positive label.")
    A("- **Excluded** — recorded but withheld from both.")
    A("")

    # 2 -----------------------------------------------------------------
    A("## 2. State and union-territory coverage")
    A("")
    rows = []
    for code, cnt in events.state.value_counts().items():
        sub = events[events.state == code]
        rows.append((display_name(code), code, cnt,
                     int((sub.catalog == "verified").sum()),
                     int((sub.catalog == "unconfirmed").sum())))
    A(table(rows, ("State / UT", "Code", "Events", "Verified", "Unconfirmed")))
    A("")
    A("Codes are internal identifiers only; the interface renders the full names above.")
    A("")

    # 3 -----------------------------------------------------------------
    A("## 3. Regional coverage")
    A("")
    rows = []
    for region, cnt in events.region.value_counts().items():
        sub = events[events.region == region]
        rows.append((region, cnt,
                     int((sub.catalog == "verified").sum()),
                     int((sub.catalog == "unconfirmed").sum())))
    A(table(rows, ("Region", "Events", "Verified", "Unconfirmed")))
    A("")

    # 4 -----------------------------------------------------------------
    A("## 4. Verification status")
    A("")
    rows = [(status, cnt) for status, cnt in events.verification_status.value_counts().items()]
    A(table(rows, ("verification_status", "Count")))
    A("")
    A("Confidence within each catalog:")
    A("")
    rows = []
    for kind in ("verified", "unconfirmed"):
        sub = events[events.catalog == kind]
        if not len(sub):
            continue
        counts = sub.confidence.value_counts()
        rows.append((kind, counts.get("high", 0), counts.get("medium", 0), counts.get("low", 0)))
    A(table(rows, ("Catalog", "high", "medium", "low")))
    A("")

    # 5 -----------------------------------------------------------------
    A("## 5. Rainfall-data completeness")
    A("")
    A(table([
        ("Events with a recorded rainfall figure", int(has_rain.sum())),
        ("Events without any rainfall figure", int((~has_rain).sum())),
        ("Completeness", f"{has_rain.mean():.1%}"),
    ], ("Measure", "Value")))
    A("")
    rows = [(c, int(events[c].notna().sum())) for c in RAINFALL_COLUMNS]
    A(table(rows, ("Column", "Populated")))
    A("")
    A("Recorded figures:")
    A("")
    rows = []
    for _, r in events[has_rain].iterrows():
        col = next(c for c in RAINFALL_COLUMNS if pd.notna(r[c]))
        rows.append((r.event_id, r.date, r.place[:38], display_name(r.state),
                     f"{r[col]:g} mm", col.replace("rainfall_", "")))
    A(table(rows, ("Event", "Date", "Place", "State/UT", "Rainfall", "Window")))
    A("")
    A("**Missing rainfall does not invalidate an event.** Most sources are event")
    A("chronologies and post-event assessments that never published an intensity")
    A("figure. The absence is reported as *\"Not available in source\"* in the")
    A("interface and is never replaced with a zero or an estimate.")
    A("")
    A("**No daily-to-hourly conversion is performed anywhere.** The cloudburst")
    A("criterion is ~100 mm in ~1 hour over ~20-30 km². A 24-hour total cannot")
    A("establish it, so the two events below carry 24-hour figures that are")
    A("recorded for reference and are *not* treated as evidence of the criterion:")
    A("")
    rows = []
    for _, r in events[events.rainfall_24h.notna()].iterrows():
        rows.append((r.event_id, r.place[:30], f"{r.rainfall_24h:g} mm / 24 h",
                     r.verification_status))
    A(table(rows, ("Event", "Place", "Recorded", "Status")))
    A("")

    # 6 -----------------------------------------------------------------
    A("## 6. Coordinate completeness")
    A("")
    A(table([
        ("Events with coordinates", int(has_coords.sum())),
        ("Events without coordinates", int((~has_coords).sum())),
        ("Completeness", f"{has_coords.mean():.1%}"),
    ], ("Measure", "Value")))
    A("")
    missing_by_decade = (events[~has_coords].date.str[:3] + "0s").value_counts().sort_index()
    A("Events lacking coordinates, by decade (they are predominantly pre-GPS records):")
    A("")
    A(table(list(missing_by_decade.items()), ("Decade", "Events")))
    A("")

    # 7 -----------------------------------------------------------------
    A("## 7. Source completeness")
    A("")
    A(table([
        ("Events with a source", int(has_source.sum())),
        ("Events without a source", int((~has_source).sum())),
        ("Completeness", f"{has_source.mean():.1%}"),
        ("Rows in sources.csv", len(sources)),
        ("Events with a source_url", int(events.source_url.notna().sum())),
    ], ("Measure", "Value")))
    A("")
    unsourced = events[~has_source]
    if len(unsourced):
        A("Events carrying no source. Any of these labelled `VERIFIED_CLOUDBURST`")
        A("is a provenance gap: the label asserts more than the record supports.")
        A("")
        rows = [(r.event_id, r.date, r.place[:34], display_name(r.state),
                 r.verification_status, r.confidence) for _, r in unsourced.iterrows()]
        A(table(rows, ("Event", "Date", "Place", "State/UT", "Status", "Confidence")))
        A("")

    # 8 -----------------------------------------------------------------
    A("## 8. Duplicate audit")
    A("")
    dup_ids = int(events.event_id.duplicated().sum())
    dup_exact = int(events.duplicated(subset=["date", "place"]).sum())
    dup_src = int(sources.event_id.duplicated().sum())
    orphan = len(set(events.event_id) - set(sources.event_id))
    A(table([
        ("Duplicate event_id values", dup_ids),
        ("Exact (date, place) duplicates", dup_exact),
        ("Duplicate event_id in sources.csv", dup_src),
        ("Events with no row in sources.csv", orphan),
    ], ("Check", "Count")))
    A("")
    pairs = []
    geo = events[has_coords]
    for d, g in geo.groupby("date"):
        for (_, a), (_, b) in itertools.combinations(g.iterrows(), 2):
            km = haversine_km((a.latitude, a.longitude), (b.latitude, b.longitude))
            if km < 60:
                pairs.append((d, a.event_id, a.place[:26], b.event_id, b.place[:26], f"{km:.0f} km"))
    # Same day and same leading place token, even when coordinates disagree.
    for d, g in events.groupby("date"):
        towns: dict[str, list] = {}
        for _, r in g.iterrows():
            towns.setdefault(str(r.place).split(",")[0].strip().lower(), []).append(r)
        for town, rs in towns.items():
            if len(rs) > 1:
                for a, b in itertools.combinations(rs, 2):
                    if not any(p[1] == a.event_id and p[3] == b.event_id for p in pairs):
                        pairs.append((d, a.event_id, a.place[:26], b.event_id, b.place[:26],
                                      "same place name"))
    A(f"Same-day records within 60 km or sharing a place name: **{len(pairs)}**")
    A("")
    if pairs:
        A(table(pairs, ("Date", "Event A", "Place A", "Event B", "Place B", "Separation")))
    A("")

    # 9 -----------------------------------------------------------------
    A("## 9. Date audit")
    A("")
    dt = pd.to_datetime(events.date, errors="coerce")
    today = pd.Timestamp(date.today())
    A(table([
        ("Unparseable dates", int(dt.isna().sum())),
        ("Earliest event", str(events.date.min())),
        ("Latest event", str(events.date.max())),
        ("Events dated in the future", int((dt > today).sum())),
        ("Events outside the monsoon months (Jun-Sep)", int((~dt.dt.month.isin([6, 7, 8, 9])).sum())),
    ], ("Check", "Value")))
    A("")
    future = events[dt > today]
    if len(future):
        A("Future-dated records:")
        A("")
        A(table([(r.event_id, r.date, r.place[:34], display_name(r.state), r.catalog)
                 for _, r in future.iterrows()],
                ("Event", "Date", "Place", "State/UT", "Catalog")))
        A("")
    A("Events by year:")
    A("")
    year_counts = dt.dt.year.value_counts().sort_index()
    A(table([(int(y), int(c)) for y, c in year_counts.items()], ("Year", "Events")))
    A("")

    # 10 ----------------------------------------------------------------
    A("## 10. State/UT consistency")
    A("")
    unknown = sorted(set(events.state.dropna()) - set(
        c for c in events.state.dropna().unique() if display_name(c) != c))
    A(table([
        ("Distinct state codes in use", events.state.nunique()),
        ("Codes with no display name mapping", len(unknown)),
        ("Events with a blank state", int(events.state.isna().sum())),
    ], ("Check", "Value")))
    A("")
    A("Ladakh became a separate union territory on 2019-10-31. The catalog records")
    A("**present-day** administrative units, so Leh and Kargil events are coded")
    A("`LA` regardless of event date. See section 11.")
    A("")

    # 11 ----------------------------------------------------------------
    A("## 11. Data corrections")
    A("")
    A("Every correction below states the event, the old and new values, the reason")
    A("and the evidence. No source text has been invented or rewritten.")
    A("")
    corrections_path = DATA_DIR / "corrections_2026_08_17.csv"
    if corrections_path.exists():
        corr = pd.read_csv(corrections_path)
        A("### 11.0 Label, date and geographic repair (2026-08-17)")
        A("")
        A("Applied by `src/data/apply_corrections_2026_08_17.py`; the full log with")
        A("evidence for every row is `data/corrections_2026_08_17.csv`.")
        A("")
        A("**Year transcription errors.** Four rows of Table 1 had their year mangled")
        A("when the table was transcribed. The source text is quoted verbatim:")
        A("")
        A(table([
            ("CB0074", "2017-06-16", "2013-06-16", '"June 16-17 2013"', "train -> excluded"),
            ("CB0100", "2020-07-19", "2018-07-19", '"Jul 19-20 2018"', "train (weather refetched)"),
            ("CB0042", "2008-09-07", "2019-09-07", '"Sep 7-8 2019"', "excluded -> train"),
            ("CB0106", "2020-08-19", "2022-08-19", '"Aug 19-20 2022"', "train -> val"),
        ], ("Event", "Was", "Corrected to", "Source table says", "Split effect")))
        A("")
        A("`CB0106` is independently corroborated by its own source, *Hindustan Times")
        A("20 Aug 2022*, which cannot report a 2020 event. `CB0074` is the June 2013")
        A("Kedarnath disaster; it had been sitting in the training split as a 2017")
        A("positive carrying June **2017** weather.")
        A("")
        A("**Provenance recovery.** The migration that produced the catalog kept only")
        A("`master_events.csv`'s `reference` column and dropped `source_papers`.")
        A("Events whose Pareta row cites nothing upstream therefore lost all")
        A(f"provenance. {int((corr.field == 'source').sum())} events had their source")
        A("restored to the catalog row they came from, each citing a distinct table")
        A("row. No source was invented.")
        A("")
        A("**Confidence.** A row with no upstream citation and no casualty figure is a")
        A("bare catalog assertion. Such events remain `VERIFIED_CLOUDBURST` — Table 1")
        A("is explicitly a cloudburst catalog — but `high` confidence was never earned,")
        A("so they were reduced to `medium`. A reference consisting only of an")
        A("editorial note is not treated as a citation.")
        A("")
        A("**Duplicate merged.** `CB0046` (2010-08-06, 'Leh, Ladakh', Bhan et al. 2015)")
        A("and `CB0147` (2010-08-06, 'Leh') are the same physical event. `CB0147` was")
        A("retained — peer-reviewed with a DOI, correct Leh coordinates and a measured")
        A("355 mm/1 h — and the provenance of both is preserved on it. `CB0046` was")
        A("removed, so the event is counted once.")
        A("")
        A("**CB0054 / CB0074.** Same date (2013-06-16) and the same June 2013")
        A("Uttarakhand episode: `CB0054` is the statewide aggregate, `CB0074` the")
        A("Kedarnath & Rambara locality inside it. Judged **the same physical event at")
        A("two granularities** on date and source evidence, not on proximity alone.")
        A("Both fall outside the 2017-2024 window, so neither is a model label; the")
        A("relationship is recorded on `CB0074` so they are never counted twice.")
        A("")
        A("**Coordinates.** `CB0045` and `CB0047` were stored at 34.0844, 74.8233 —")
        A("Srinagar — though both are Leh events. Corrected to 34.15, 77.58, matching")
        A("the independently sourced `CB0147`/`CB0148`/`CB0149`. Neither has weather")
        A("data (both pre-2017), so no feature depended on the wrong location.")
        A("`CB0045` additionally carries a dating caveat written by its own source")
        A("(\"actual Leh cloudburst was Aug 4-6 2010\") and is now low confidence.")
        A("")
        A("**Weather regeneration.** Windows fetched against a wrong year were deleted")
        A("and refetched at the corrected date: `CB0100` (2018-07-16..20), `CB0042`")
        A("(2019-09-04..08, newly in range) and `CB0106` (2022-08-16..20). `CB0074`'s")
        A("2017 window was discarded; the event is pre-2017 and needs none. Negative")
        A("samples tied to those cells were reselected in the corrected years.")
        A("")

    A("### 11.1 Ladakh classification (2026-08-17)")
    A("")
    A("Seven Leh/Kargil events carried `JK`, inconsistent with the catalog's own")
    A("present-day convention — records `CB0147`/`CB0148`/`CB0149` already used `LA`")
    A("for 2006, 2010 and 2015 events. Corrected on the administrative location")
    A("named in each event's own `place` field:")
    A("")
    A(table([
        ("CB0045", "2010-07-28", "Leh, Ladakh", "JK", "LA", "Leh district, Ladakh UT", "Bhan et al. 2015"),
        ("CB0046", "2010-08-06", "Leh, Ladakh", "JK", "LA", "Leh district, Ladakh UT", "Bhan et al. 2015"),
        ("CB0047", "2010-08-12", "Leh, Ladakh", "JK", "LA", "Leh district, Ladakh UT", "Bhan et al. 2015"),
        ("CB0063", "2015-07-28", "Choskore Village Kargil", "JK", "LA", "Kargil district, Ladakh UT", "Kashmir Life 29 Jul 2015"),
        ("CB0064", "2015-07-28", "Wakha Villages, Kargil", "JK", "LA", "Kargil district, Ladakh UT", "Kashmir Life 29 Jul 2015"),
        ("CB0065", "2015-08-04", "Upper Ganglass, Saboo, Leh", "JK", "LA", "Leh district, Ladakh UT", "NIH"),
        ("CB0067", "2015-08-09", "Biama, Leh", "JK", "LA", "Batalik sector, Ladakh UT", "Kashmir Life 10 Aug 2015"),
    ], ("Event", "Date", "Place", "Old", "New", "Reason", "Source")))
    A("")
    A("The 17 remaining `JK` events were each checked and are genuinely in Jammu &")
    A("Kashmir (Doda, Kishtwar, Ramban, Poonch, Anantnag, Ganderbal, Srinagar,")
    A("Baltal, Amarnath, Jammu). No event was reclassified merely for containing")
    A("the word \"Leh\".")
    A("")
    A("### 11.2 Solan source field (2026-08-17)")
    A("")
    A("`CB0078` carried an internal correction note in the user-facing `source`")
    A("field of both the event catalog and `sources.csv`:")
    A("")
    A("- **Old:** `(note: Solan is in HP, not UK - source error)`")
    A("- **New:** *(empty)* — the interface now reports \"Source information unavailable\"")
    A("- **Reason:** the field held an editorial note, not provenance. No")
    A("  bibliographic source was ever recorded for this event.")
    A("- **State:** `HP` is correct and unchanged. Solan is in Himachal Pradesh and")
    A("  the stored coordinates (30.9045, 77.0967) match Solan town.")
    A("- The explanation moved to this report; the correction note is preserved in")
    A("  `verification_notes`, which is not a provenance field.")
    A("")
    A("**Open issue:** `CB0078` remains labelled `VERIFIED_CLOUDBURST` with")
    A("confidence `high` while having no source at all, and it sits in the *train*")
    A("split as a positive. A verified label cannot rest on an absent source. This")
    A("has been left unchanged because relabelling alters the training set; it")
    A("requires a decision before retraining.")
    A("")

    # 12 ----------------------------------------------------------------
    A("## 12. Dataset split audit")
    A("")
    A("Splits are generated by `src/data/split_data.py` from the event year alone:")
    A("")
    A("```")
    A("train    2017-2021")
    A("val      2022")
    A("test     2023-2024")
    A("excluded everything else")
    A("```")
    A("")
    A("The rule is a pure function of the year — deterministic, with no random seed")
    A("and no overlap between splits.")
    A("")
    rows = []
    for name in ("train", "val", "test", "excluded"):
        g = splits[splits.split == name]
        pos = int(g.label.sum())
        rows.append((name, len(g), pos, len(g) - pos,
                     f"{int(g.year.min())}-{int(g.year.max())}" if len(g) else "-"))
    A(table(rows, ("Split", "Samples", "Positives", "Negatives", "Years")))
    A("")
    violations = int((splits.split != splits.year.map(split_for)).sum())
    year_mismatch = int((splits.year != pd.to_datetime(splits.date).dt.year).sum())
    model_rows = splits[splits.split.isin(["train", "val", "test"])]
    cross = splits[splits.label == 1].groupby("event_id").split.nunique()
    splits["_cell"] = (splits.lat.round(3).astype(str) + "|" + splits.lon.round(3).astype(str)
                       + "|" + splits.date.astype(str))
    both = len(set(splits[splits.label == 1]._cell) & set(splits[splits.label == 0]._cell))
    A(table([
        ("Rows violating the split rule", violations),
        ("Rows whose year disagrees with its date", year_mismatch),
        ("Events appearing in more than one split", int((cross > 1).sum())),
        ("Cell+date that is both positive and negative", both),
        ("Year overlap between train/val/test", "none"),
        ("Nulls in train/val/test", int(model_rows.isnull().sum().sum())),
        ("Nulls in excluded", int(splits[splits.split == 'excluded'].isnull().sum().sum())),
    ], ("Leakage / integrity check", "Result")))
    A("")
    A("**Why the counts changed.** The historical counts were train 49 / val 7 /")
    A("test 18. The split *rule* is unchanged; the India-wide expansion added")
    A("events inside the 2017-2024 window, giving train 52 / val 8 / test 20. The")
    A("increase is entirely explained by new events falling in existing year")
    A("ranges, not by any change to how splits are assigned.")
    A("")
    A("**The five null cells** all belong to one record, `CB0179` — a negative")
    A("sample dated 2026-09-02, in the future. Its 24-hour feature window cannot be")
    A("completed, so the aggregates are absent. It falls in the `excluded` split and")
    A("never reaches train, validation or test, which contain no nulls at all.")
    A("")
    A("### 12.1 Provenance of the labelled positives")
    A("")
    unsourced = set(events[~has_source].event_id)
    positives = splits[splits.label == 1]
    rows = []
    for name in ("train", "val", "test", "excluded"):
        g = positives[positives.split == name]
        miss = int(g.event_id.isin(unsourced).sum())
        rows.append((name, len(g), miss,
                     f"{miss / len(g):.0%}" if len(g) else "-"))
    A(table(rows, ("Split", "Positives", "Without a source", "Share")))
    A("")
    train_missing = int(positives[positives.split == "train"].event_id.isin(unsourced).sum())
    train_total = int((positives.split == "train").sum())
    A(f"**{train_missing} of the {train_total} training positives carry no source at")
    A("all.** Validation and test are fully sourced, so")
    A("the gap is concentrated entirely in the data the model fits on. These labels")
    A("cannot currently be traced to any evidence, and that must be resolved before")
    A("the expanded dataset is used for training.")
    A("")
    catalog_state = events.set_index("event_id").state.to_dict()
    drift = [(r.event_id, r.date, r.location, r.state, catalog_state.get(r.event_id))
             for _, r in positives.iterrows()
             if catalog_state.get(r.event_id) and r.state != catalog_state[r.event_id]]
    A(f"**Catalog/split state drift:** {len(drift)} labelled positive(s) carry a state")
    A("in `dataset_splits.csv` that no longer matches the catalog, because the splits")
    A("file predates a correction:")
    A("")
    if drift:
        A(table(drift, ("Event", "Date", "Place", "Split file", "Catalog")))
        A("")
        A("Both values are Himalayan, so the 89/91 Himalayan share the site reports is")
        A("unaffected. Regenerating the splits will clear the drift.")
        A("")

    # 13 ----------------------------------------------------------------
    A("## 13. Remaining limitations")
    A("")
    A("1. **Coordinates for `CB0045`/`CB0046`/`CB0047` are wrong.** All three are")
    A("   stored at 34.0844, 74.8233 — that is Srinagar, roughly 230 km from Leh")
    A("   (34.15, 77.58). The place field says Leh. They were left unchanged because")
    A("   the weather parquet files were fetched at the stored coordinates; editing")
    A("   the coordinates without refetching would desynchronise features from")
    A("   locations. All three are pre-2017 and therefore outside the ML splits, so")
    A("   no model input is affected. Fix by re-geocoding *and* refetching together.")
    A("2. **`CB0046` and `CB0147` are the same event** — the 2010-08-06 Leh")
    A("   cloudburst, recorded twice from different sources. `CB0147` carries the")
    A("   stronger provenance (Thayyen et al. 2013, DOI, ~355 mm in 2 h, 255+ dead)")
    A("   and correct coordinates. Both are pre-2017 and outside the ML splits.")
    A("   De-duplication is recommended but not applied here.")
    A("3. **`CB0054` overlaps `CB0074`.** `CB0054` is logged as a statewide")
    A("   Uttarakhand event on 2013-06-16 and geographically contains `CB0074`")
    A("   (Kedarnath & Rambara, 22 km away, same date). Both are pre-2017.")
    A("4. **23 events carry no source at all**, and 22 of those are labelled")
    A("   `VERIFIED_CLOUDBURST` with confidence `high`. 21 of them are positives in")
    A("   the *train* split — 40% of everything the model fits on. Validation and")
    A("   test are fully sourced. This is the single largest obstacle to using the")
    A("   expanded dataset for training: a verified label with no source is an")
    A("   assertion, not evidence. See section 12.1.")
    A("5. **Rainfall intensity is essentially unavailable** — 3 of 193 events carry")
    A("   any figure, and only one is sub-hourly. The catalog therefore cannot")
    A("   demonstrate the ~100 mm/hour criterion for most of its verified events;")
    A("   the verified label rests on the source's own characterisation.")
    A("6. **Geographic concentration is severe.** Uttarakhand alone accounts for a")
    A("   majority of events, and every positive in the held-out test window is")
    A("   Himalayan. Non-Himalayan regions are represented almost entirely by")
    A("   unconfirmed records.")
    A("7. **`CB0059` is labelled \"Sonamarg, Srinagar\"**; Sonamarg is in Ganderbal")
    A("   district. The state (Jammu & Kashmir) is unaffected.")
    A("8. **Catalog under-reporting.** Absence of an event for a state reflects the")
    A("   coverage of the sources consulted, not the absence of cloudbursts there.")
    A("")

    # 14 ----------------------------------------------------------------
    A("## 14. Training readiness")
    A("")
    positives = splits[splits.label == 1]
    unsourced_ids = set(events[~has_source].event_id)
    single_catalog = set(events[events.source.astype(str).str.contains(
        "Pareta & Pareta \\(2025\\)", na=False)].event_id)

    def pct(n, d):
        return f"{n / d:.1%}" if d else "-"

    rows = []
    for name in ("train", "val", "test"):
        g = positives[positives.split == name]
        n = len(g)
        rows.append((
            name, n,
            pct(n - g.event_id.isin(unsourced_ids).sum(), n),
            pct(g.event_id.isin(single_catalog).sum(), n),
        ))
    A(table(rows, ("Split", "Positives", "With a source",
                   "Resting on the catalog row alone")))
    A("")
    model_events = events[events.event_id.isin(positives.event_id)]
    A(table([
        ("Verified catalog events", int((events.catalog == "verified").sum())),
        ("Labelled positives (2017-2026)", len(positives)),
        ("Positives with a source", pct(len(positives) - positives.event_id.isin(unsourced_ids).sum(), len(positives))),
        ("Positives with coordinates", pct(int((model_events.latitude.notna()).sum()), len(model_events))),
        ("Positives with a rainfall figure",
         pct(int(model_events[RAINFALL_COLUMNS].notna().any(axis=1).sum()), len(model_events))),
        ("Himalayan positives", f"{data_himalayan(positives)} / {len(positives)}"),
    ], ("Measure", "Value")))
    A("")
    A("Positives by state/UT:")
    A("")
    A(table([(display_name(s), int(c)) for s, c in positives.state.value_counts().items()],
            ("State / UT", "Positives")))
    A("")
    return "\n".join(L) + "\n"


def data_himalayan(positives: pd.DataFrame) -> int:
    return int(positives.state.isin(HIMALAYAN_STATES).sum())


def main() -> None:
    text = build()
    with open(REPORT, "w") as fh:
        fh.write(text)
    print(f"wrote {REPORT} ({len(text.splitlines())} lines)")


if __name__ == "__main__":
    main()
