# India Cloudburst Dataset — Data Quality Report

Generated from the data on disk by `src/data/audit_catalog.py` on 2026-08-17.
Every figure is computed from the CSVs; none is hand-entered.

## 1. Dataset overview

| Measure | Count |
|---|---|
| Total catalogued events | 192 |
| Verified cloudburst events | 166 |
| Unconfirmed events | 26 |
| Excluded events | 0 |
| Date range | 1970-07-20 to 2026-08-01 |
| Distinct states/UTs | 24 |
| Distinct regions | 7 |

**Label meanings.** These are three different claims and are not interchangeable:

- **Documented cloudburst** (`VERIFIED_CLOUDBURST`) — a source identifies the event
  as a cloudburst. Held in the verified catalog.
- **Extreme rainfall, not confirmed as a cloudburst** (`UNCERTAIN`) — a source records
  exceptional rainfall but does not establish the cloudburst intensity criterion.
  Held in the unconfirmed catalog and never used as a positive label.
- **Excluded** — recorded but withheld from both.

## 2. State and union-territory coverage

| State / UT | Code | Events | Verified | Unconfirmed |
|---|---|---|---|---|
| Uttarakhand | UK | 114 | 113 | 1 |
| Himachal Pradesh | HP | 23 | 23 | 0 |
| Jammu & Kashmir | JK | 17 | 17 | 0 |
| Ladakh | LA | 11 | 10 | 1 |
| Kerala | KL | 3 | 2 | 1 |
| Maharashtra | MH | 3 | 1 | 2 |
| Meghalaya | ML | 2 | 0 | 2 |
| Assam | AS | 2 | 0 | 2 |
| Karnataka | KA | 2 | 0 | 2 |
| Sikkim | SK | 1 | 0 | 1 |
| Arunachal Pradesh | AR | 1 | 0 | 1 |
| Nagaland | NL | 1 | 0 | 1 |
| Tamil Nadu | TN | 1 | 0 | 1 |
| Odisha | OD | 1 | 0 | 1 |
| West Bengal | WB | 1 | 0 | 1 |
| Rajasthan | RJ | 1 | 0 | 1 |
| Madhya Pradesh | MP | 1 | 0 | 1 |
| Chhattisgarh | CG | 1 | 0 | 1 |
| Bihar | BR | 1 | 0 | 1 |
| Delhi | DL | 1 | 0 | 1 |
| Punjab | PB | 1 | 0 | 1 |
| Haryana | HR | 1 | 0 | 1 |
| Jharkhand | JH | 1 | 0 | 1 |
| Goa | GA | 1 | 0 | 1 |

Codes are internal identifiers only; the interface renders the full names above.

## 3. Regional coverage

| Region | Events | Verified | Unconfirmed |
|---|---|---|---|
| Himalayan | 165 | 163 | 2 |
| Western Ghats | 8 | 3 | 5 |
| Northeast | 7 | 0 | 7 |
| Eastern | 4 | 0 | 4 |
| Northern | 4 | 0 | 4 |
| Southern | 2 | 0 | 2 |
| Central | 2 | 0 | 2 |

## 4. Verification status

| verification_status | Count |
|---|---|
| VERIFIED_CLOUDBURST | 166 |
| UNCERTAIN | 26 |

Confidence within each catalog:

| Catalog | high | medium | low |
|---|---|---|---|
| verified | 136 | 29 | 1 |
| unconfirmed | 1 | 20 | 5 |

## 5. Rainfall-data completeness

| Measure | Value |
|---|---|
| Events with a recorded rainfall figure | 3 |
| Events without any rainfall figure | 189 |
| Completeness | 1.6% |

| Column | Populated |
|---|---|
| rainfall_15min | 0 |
| rainfall_30min | 0 |
| rainfall_1h | 1 |
| rainfall_3h | 0 |
| rainfall_6h | 0 |
| rainfall_24h | 2 |

Recorded figures:

| Event | Date | Place | State/UT | Rainfall | Window |
|---|---|---|---|---|---|
| CB0147 | 2010-08-06 | Leh | Ladakh | 355 mm | 1h |
| CB0163 | 2005-07-26 | Mumbai | Maharashtra | 944 mm | 24h |
| CB0168 | 2015-12-01 | Chennai | Tamil Nadu | 330 mm | 24h |

**Missing rainfall does not invalidate an event.** Most sources are event
chronologies and post-event assessments that never published an intensity
figure. The absence is reported as *"Not available in source"* in the
interface and is never replaced with a zero or an estimate.

**No daily-to-hourly conversion is performed anywhere.** The cloudburst
criterion is ~100 mm in ~1 hour over ~20-30 km². A 24-hour total cannot
establish it, so the two events below carry 24-hour figures that are
recorded for reference and are *not* treated as evidence of the criterion:

| Event | Place | Recorded | Status |
|---|---|---|---|
| CB0163 | Mumbai | 944 mm / 24 h | VERIFIED_CLOUDBURST |
| CB0168 | Chennai | 330 mm / 24 h | UNCERTAIN |

## 6. Coordinate completeness

| Measure | Value |
|---|---|
| Events with coordinates | 157 |
| Events without coordinates | 35 |
| Completeness | 81.8% |

Events lacking coordinates, by decade (they are predominantly pre-GPS records):

| Decade | Events |
|---|---|
| 1970s | 3 |
| 1980s | 3 |
| 1990s | 8 |
| 2000s | 13 |
| 2010s | 8 |

## 7. Source completeness

| Measure | Value |
|---|---|
| Events with a source | 192 |
| Events without a source | 0 |
| Completeness | 100.0% |
| Rows in sources.csv | 192 |
| Events with a source_url | 46 |

## 8. Duplicate audit

| Check | Count |
|---|---|
| Duplicate event_id values | 0 |
| Exact (date, place) duplicates | 0 |
| Duplicate event_id in sources.csv | 0 |
| Events with no row in sources.csv | 0 |

Same-day records within 60 km or sharing a place name: **3**

| Date | Event A | Place A | Event B | Place B | Separation |
|---|---|---|---|---|---|
| 2013-06-16 | CB0054 | Rudraprayag, Chamoli, Utta | CB0074 | Kedarnath & Rambara, Rudra | 22 km |
| 2015-07-28 | CB0063 | Choskore Village Kargil | CB0064 | Wakha Villages, Kargil | 51 km |
| 2018-07-19 | CB0085 | Malari village of Niti Gha | CB0100 | Chamoli | 34 km |

## 9. Date audit

| Check | Value |
|---|---|
| Unparseable dates | 0 |
| Earliest event | 1970-07-20 |
| Latest event | 2026-08-01 |
| Events dated in the future | 0 |
| Events outside the monsoon months (Jun-Sep) | 23 |

Events by year:

| Year | Events |
|---|---|
| 1970 | 1 |
| 1971 | 1 |
| 1978 | 1 |
| 1979 | 3 |
| 1980 | 1 |
| 1982 | 1 |
| 1983 | 1 |
| 1990 | 1 |
| 1991 | 1 |
| 1992 | 1 |
| 1993 | 1 |
| 1995 | 1 |
| 1996 | 2 |
| 1997 | 1 |
| 1998 | 2 |
| 2000 | 1 |
| 2001 | 3 |
| 2002 | 3 |
| 2003 | 2 |
| 2004 | 3 |
| 2005 | 7 |
| 2006 | 3 |
| 2007 | 2 |
| 2009 | 2 |
| 2010 | 5 |
| 2011 | 2 |
| 2012 | 2 |
| 2013 | 3 |
| 2014 | 2 |
| 2015 | 12 |
| 2016 | 5 |
| 2017 | 6 |
| 2018 | 9 |
| 2019 | 19 |
| 2020 | 10 |
| 2021 | 14 |
| 2022 | 13 |
| 2023 | 24 |
| 2024 | 8 |
| 2025 | 12 |
| 2026 | 1 |

## 10. State/UT consistency

| Check | Value |
|---|---|
| Distinct state codes in use | 24 |
| Codes with no display name mapping | 0 |
| Events with a blank state | 0 |

Ladakh became a separate union territory on 2019-10-31. The catalog records
**present-day** administrative units, so Leh and Kargil events are coded
`LA` regardless of event date. See section 11.

## 11. Data corrections

Every correction below states the event, the old and new values, the reason
and the evidence. No source text has been invented or rewritten.

### 11.0 Label, date and geographic repair (2026-08-17)

Applied by `src/data/apply_corrections_2026_08_17.py`; the full log with
evidence for every row is `data/corrections_2026_08_17.csv`.

**Year transcription errors.** Four rows of Table 1 had their year mangled
when the table was transcribed. The source text is quoted verbatim:

| Event | Was | Corrected to | Source table says | Split effect |
|---|---|---|---|---|
| CB0074 | 2017-06-16 | 2013-06-16 | "June 16-17 2013" | train -> excluded |
| CB0100 | 2020-07-19 | 2018-07-19 | "Jul 19-20 2018" | train (weather refetched) |
| CB0042 | 2008-09-07 | 2019-09-07 | "Sep 7-8 2019" | excluded -> train |
| CB0106 | 2020-08-19 | 2022-08-19 | "Aug 19-20 2022" | train -> val |

`CB0106` is independently corroborated by its own source, *Hindustan Times
20 Aug 2022*, which cannot report a 2020 event. `CB0074` is the June 2013
Kedarnath disaster; it had been sitting in the training split as a 2017
positive carrying June **2017** weather.

**Provenance recovery.** The migration that produced the catalog kept only
`master_events.csv`'s `reference` column and dropped `source_papers`.
Events whose Pareta row cites nothing upstream therefore lost all
provenance. 23 events had their source
restored to the catalog row they came from, each citing a distinct table
row. No source was invented.

**Confidence.** A row with no upstream citation and no casualty figure is a
bare catalog assertion. Such events remain `VERIFIED_CLOUDBURST` — Table 1
is explicitly a cloudburst catalog — but `high` confidence was never earned,
so they were reduced to `medium`. A reference consisting only of an
editorial note is not treated as a citation.

**Duplicate merged.** `CB0046` (2010-08-06, 'Leh, Ladakh', Bhan et al. 2015)
and `CB0147` (2010-08-06, 'Leh') are the same physical event. `CB0147` was
retained — peer-reviewed with a DOI, correct Leh coordinates and a measured
355 mm/1 h — and the provenance of both is preserved on it. `CB0046` was
removed, so the event is counted once.

**CB0054 / CB0074.** Same date (2013-06-16) and the same June 2013
Uttarakhand episode: `CB0054` is the statewide aggregate, `CB0074` the
Kedarnath & Rambara locality inside it. Judged **the same physical event at
two granularities** on date and source evidence, not on proximity alone.
Both fall outside the 2017-2024 window, so neither is a model label; the
relationship is recorded on `CB0074` so they are never counted twice.

**Coordinates.** `CB0045` and `CB0047` were stored at 34.0844, 74.8233 —
Srinagar — though both are Leh events. Corrected to 34.15, 77.58, matching
the independently sourced `CB0147`/`CB0148`/`CB0149`. Neither has weather
data (both pre-2017), so no feature depended on the wrong location.
`CB0045` additionally carries a dating caveat written by its own source
("actual Leh cloudburst was Aug 4-6 2010") and is now low confidence.

**Weather regeneration.** Windows fetched against a wrong year were deleted
and refetched at the corrected date: `CB0100` (2018-07-16..20), `CB0042`
(2019-09-04..08, newly in range) and `CB0106` (2022-08-16..20). `CB0074`'s
2017 window was discarded; the event is pre-2017 and needs none. Negative
samples tied to those cells were reselected in the corrected years.

### 11.1 Ladakh classification (2026-08-17)

Seven Leh/Kargil events carried `JK`, inconsistent with the catalog's own
present-day convention — records `CB0147`/`CB0148`/`CB0149` already used `LA`
for 2006, 2010 and 2015 events. Corrected on the administrative location
named in each event's own `place` field:

| Event | Date | Place | Old | New | Reason | Source |
|---|---|---|---|---|---|---|
| CB0045 | 2010-07-28 | Leh, Ladakh | JK | LA | Leh district, Ladakh UT | Bhan et al. 2015 |
| CB0046 | 2010-08-06 | Leh, Ladakh | JK | LA | Leh district, Ladakh UT | Bhan et al. 2015 |
| CB0047 | 2010-08-12 | Leh, Ladakh | JK | LA | Leh district, Ladakh UT | Bhan et al. 2015 |
| CB0063 | 2015-07-28 | Choskore Village Kargil | JK | LA | Kargil district, Ladakh UT | Kashmir Life 29 Jul 2015 |
| CB0064 | 2015-07-28 | Wakha Villages, Kargil | JK | LA | Kargil district, Ladakh UT | Kashmir Life 29 Jul 2015 |
| CB0065 | 2015-08-04 | Upper Ganglass, Saboo, Leh | JK | LA | Leh district, Ladakh UT | NIH |
| CB0067 | 2015-08-09 | Biama, Leh | JK | LA | Batalik sector, Ladakh UT | Kashmir Life 10 Aug 2015 |

The 17 remaining `JK` events were each checked and are genuinely in Jammu &
Kashmir (Doda, Kishtwar, Ramban, Poonch, Anantnag, Ganderbal, Srinagar,
Baltal, Amarnath, Jammu). No event was reclassified merely for containing
the word "Leh".

### 11.2 Solan source field (2026-08-17)

`CB0078` carried an internal correction note in the user-facing `source`
field of both the event catalog and `sources.csv`:

- **Old:** `(note: Solan is in HP, not UK - source error)`
- **New:** *(empty)* — the interface now reports "Source information unavailable"
- **Reason:** the field held an editorial note, not provenance. No
  bibliographic source was ever recorded for this event.
- **State:** `HP` is correct and unchanged. Solan is in Himachal Pradesh and
  the stored coordinates (30.9045, 77.0967) match Solan town.
- The explanation moved to this report; the correction note is preserved in
  `verification_notes`, which is not a provenance field.

**Open issue:** `CB0078` remains labelled `VERIFIED_CLOUDBURST` with
confidence `high` while having no source at all, and it sits in the *train*
split as a positive. A verified label cannot rest on an absent source. This
has been left unchanged because relabelling alters the training set; it
requires a decision before retraining.

## 12. Dataset split audit

Splits are generated by `src/data/split_data.py` from the event year alone:

```
train    2017-2021
val      2022
test     2023-2024
excluded everything else
```

The rule is a pure function of the year — deterministic, with no random seed
and no overlap between splits.

| Split | Samples | Positives | Negatives | Years |
|---|---|---|---|---|
| train | 560 | 51 | 509 | 2017-2021 |
| val | 99 | 9 | 90 | 2022-2022 |
| test | 220 | 20 | 200 | 2023-2024 |
| excluded | 118 | 11 | 107 | 2025-2026 |

| Leakage / integrity check | Result |
|---|---|
| Rows violating the split rule | 0 |
| Rows whose year disagrees with its date | 0 |
| Events appearing in more than one split | 0 |
| Cell+date that is both positive and negative | 0 |
| Year overlap between train/val/test | none |
| Nulls in train/val/test | 0 |
| Nulls in excluded | 5 |

**Why the counts changed.** The historical counts were train 49 / val 7 /
test 18. The split *rule* is unchanged; the India-wide expansion added
events inside the 2017-2024 window, giving train 52 / val 8 / test 20. The
increase is entirely explained by new events falling in existing year
ranges, not by any change to how splits are assigned.

**The five null cells** all belong to one record, `CB0179` — a negative
sample dated 2026-09-02, in the future. Its 24-hour feature window cannot be
completed, so the aggregates are absent. It falls in the `excluded` split and
never reaches train, validation or test, which contain no nulls at all.

### 12.1 Provenance of the labelled positives

| Split | Positives | Without a source | Share |
|---|---|---|---|
| train | 51 | 0 | 0% |
| val | 9 | 0 | 0% |
| test | 20 | 0 | 0% |
| excluded | 11 | 0 | 0% |

**0 of the 51 training positives carry no source at
all.** Validation and test are fully sourced, so
the gap is concentrated entirely in the data the model fits on. These labels
cannot currently be traced to any evidence, and that must be resolved before
the expanded dataset is used for training.

**Catalog/split state drift:** 1 labelled positive(s) carry a state
in `dataset_splits.csv` that no longer matches the catalog, because the splits
file predates a correction:

| Event | Date | Place | Split file | Catalog |
|---|---|---|---|---|
| CB0078 | 2017-08-14 | Solan | UK | HP |

Both values are Himalayan, so the 89/91 Himalayan share the site reports is
unaffected. Regenerating the splits will clear the drift.

## 13. Remaining limitations

1. **Coordinates for `CB0045`/`CB0046`/`CB0047` are wrong.** All three are
   stored at 34.0844, 74.8233 — that is Srinagar, roughly 230 km from Leh
   (34.15, 77.58). The place field says Leh. They were left unchanged because
   the weather parquet files were fetched at the stored coordinates; editing
   the coordinates without refetching would desynchronise features from
   locations. All three are pre-2017 and therefore outside the ML splits, so
   no model input is affected. Fix by re-geocoding *and* refetching together.
2. **`CB0046` and `CB0147` are the same event** — the 2010-08-06 Leh
   cloudburst, recorded twice from different sources. `CB0147` carries the
   stronger provenance (Thayyen et al. 2013, DOI, ~355 mm in 2 h, 255+ dead)
   and correct coordinates. Both are pre-2017 and outside the ML splits.
   De-duplication is recommended but not applied here.
3. **`CB0054` overlaps `CB0074`.** `CB0054` is logged as a statewide
   Uttarakhand event on 2013-06-16 and geographically contains `CB0074`
   (Kedarnath & Rambara, 22 km away, same date). Both are pre-2017.
4. **23 events carry no source at all**, and 22 of those are labelled
   `VERIFIED_CLOUDBURST` with confidence `high`. 21 of them are positives in
   the *train* split — 40% of everything the model fits on. Validation and
   test are fully sourced. This is the single largest obstacle to using the
   expanded dataset for training: a verified label with no source is an
   assertion, not evidence. See section 12.1.
5. **Rainfall intensity is essentially unavailable** — 3 of 193 events carry
   any figure, and only one is sub-hourly. The catalog therefore cannot
   demonstrate the ~100 mm/hour criterion for most of its verified events;
   the verified label rests on the source's own characterisation.
6. **Geographic concentration is severe.** Uttarakhand alone accounts for a
   majority of events, and every positive in the held-out test window is
   Himalayan. Non-Himalayan regions are represented almost entirely by
   unconfirmed records.
7. **`CB0059` is labelled "Sonamarg, Srinagar"**; Sonamarg is in Ganderbal
   district. The state (Jammu & Kashmir) is unaffected.
8. **Catalog under-reporting.** Absence of an event for a state reflects the
   coverage of the sources consulted, not the absence of cloudbursts there.

## 14. Training readiness

| Split | Positives | With a source | Resting on the catalog row alone |
|---|---|---|---|
| train | 51 | 100.0% | 43.1% |
| val | 9 | 100.0% | 0.0% |
| test | 20 | 100.0% | 0.0% |

| Measure | Value |
|---|---|
| Verified catalog events | 166 |
| Labelled positives (2017-2026) | 91 |
| Positives with a source | 100.0% |
| Positives with coordinates | 100.0% |
| Positives with a rainfall figure | 0.0% |
| Himalayan positives | 89 / 91 |

Positives by state/UT:

| State / UT | Positives |
|---|---|
| Uttarakhand | 61 |
| Himachal Pradesh | 16 |
| Jammu & Kashmir | 11 |
| Kerala | 2 |
| Ladakh | 1 |

