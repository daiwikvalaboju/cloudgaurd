# Event Merge Notes

Two peer-reviewed event catalogs were merged into `data/events/master_events.csv`:

| Source | Scope | Events | Reference |
|---|---|---|---|
| Pareta & Pareta (2025), *Natural Hazards* 121:9161–9193, Table 1 | Himalayas, 1970–2024 | 116 | DOI 10.1007/s11069-025-07173-8 |
| Khanduri (2020), *International Journal of Earth Sciences Knowledge and Applications* 2(3), Table 2 | Uttarakhand, 1970–2019 | 50 | DergiPark 778939 |

## Method

1. Pareta rows kept as the base table (116).
2. Each Khanduri row was manually compared against Pareta rows on:
   - event date (with ±1–2 day tolerance, since catalogs disagree by a day),
   - location (same village under a different spelling, or a different village in the same
     event/multi-village burst),
   - impact text (killed/injured/damage figures must be consistent).
3. Only clear same-event pairings were merged (embedded as `MANUAL_MATCH` in
   `src/events/merge_events.py`). Ambiguous nearby-date rows were kept separate to avoid
   wrongly merging distinct events.

## Result

- **146 unique events** (95 pareta-only, 30 khanduri-only, 21 merged).
- 112 Uttarakhand, 18 Jammu & Kashmir, 15 Himachal Pradesh, 1 J&K* (flagged).
- Date precision: 134 exact-day, 9 day-range, 3 month-only (month-only rows are all pre-2017
  and are excluded from the IFS-based training set).
- No event rows have a missing date.
- 74 events fall in the 2017–2024 window covered by the IFS HRES forecast archive (the ML
  training/validation set).

## Manual merge decisions (Khanduri # -> Pareta source_no)

All pairings below are the same event in both papers (matching damage figures), merged:

- K1 Ganai, Chamoli 1970-07-20 == P1 Belakuchi, Alaknanda Valley (200 killed, Joshi & Kumar 2006)
- K4 Saikot == P2 Saikot-Chamoli 1979-06-17 (3 killed)
- K5 Kuntha == P3 Kuntha-Rudraprayag 1979-08-17 (39 killed)
- K6 Sirwari == P4 Sirwari-Rudraprayag 1979-08-17 (13 killed)
- K8 Mandakhal Chennil == P5 Mandakhal Chennil-Pauri Garhwal 1982-07-31
- K9 Karmi/Kapkot == P6 Karmi-Kapkote Bageshwar 1983 (25 killed; Khanduri says 23 Jul, Pareta 22 Jul)
- K10 Nilkanth == P7 Nilkanth-Puri Garhwal 1990-07-09 (100 killed)
- K11 Dewar Khadora & Gangolgoan == P8 1991-08-16
- K12 Khankrakhet/Gadni == P9 Gadni, Chamoli 1992-09-02
- K14 Bhintai == P10 Bhintai-Pauri Garhwal 1995-08-13 (13 killed)
- K15 Berinaga == P11 Berinaga Pithoragarh 1996-07-17 (18 killed)
- K17 Bhenti-Paundar, Okhimath tehsil == P13 Okhimath-Rudraprayag 1998-08-11..19 (103 killed;
  identical death toll, tehsil and damage text; Pareta gives no date for P13, so the date
  range 11–19 Aug 1998 comes from Khanduri) — added 2026-08-16
- K18 Malpa == P14 Malpa, Kali Valley 1998-08-17 (221 killed)
- K21 Gona == P16 Gona, Tehri 2001-08-31 (7 killed)
- K40 Okhimath == P27 Ukhimath, Rudraprayag 2012-09-13 (69 killed)
- K42 Kemra+Siliara == P42 Kemra + P43 Siliara, Kothiara, Tehri 2016-05-28 (one event, two villages)
- K43 Didihat/Bastari/Naulra == P44 Pithoragarh and Chamoli 2016-07-01
- K45 Mangti & Malpa, Dharachula == P50 Pithoragarh 2017-08-14 (9 killed)
- K46 Yamnotri == P56 Uttarkashi 2018-07-17
- K49 Mori tehsil == P63 Tikochi/Makudi/Arakot, Uttarkashi 2019-08-18 (21 killed)

## Deliberately NOT merged (kept khanduri-only)

- **K45 date row P49 Solan** (2017-08-14, HP) is a different event from K45 Pithoragarh.
- **K47 Malari 2018-07-19** (Chamoli) vs P55 Chamoli 2018-07-16 / P56 Uttarkashi 2018-07-17:
  adjacent but distinct events; no Pareta row matches Malari.
- **K48 Padmalla-Faldiya 2019-08-08..09** (Dewal block, Chamoli) vs P60/P61 (Rudraprayag
  2019-08-07/09): the 2019-08-07–09 Rudraprayag events are separate district events.
- **K50 Govindghat 2019-09-06..07** (Chamoli) vs P66 "Pithoragarh 2019-09-06": Pareta's P66
  district label looks inconsistent with Govindghat (Chamoli); kept separate.
- **K41 2013-06-16..17 statewide (Kedarnath)** has no matching Pareta row (Pareta's only 2013
  entry is P28 2013-09-14 Ukhimath).
- All other pre-2017 Uttarakhand rows (2,3,7,13,16,19,20,22–39) have no Pareta candidate.

## Caveats

- Event catalogs differ on exact dates (e.g., K9: 23 vs 22 Jul 1983) and village spellings;
  merged rows use the Pareta date where available, otherwise the Khanduri date (K17/P13).
  Range dates are kept in `date_end` where ranges exist.
- Re-running `merge_events.py` renumbers `event_id`s; use `src/events/remap_event_ids.py`
  after regeneration to keep downstream artifacts (weather parquets, manifests, geocodes,
  dataset) consistent.
- Locations are not yet point-exact; geocoding output is in `data/events/event_locations.csv`
  with a `coord_source` column (nominatim / nominatim_low_confidence / unresolved).
- These are *reported* cloudburst events; under-reporting is likely. Absence from this list is
  not proof that no cloudburst occurred (relevant for negative sampling).
