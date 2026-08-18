# Phase 10 — Tests, Data-Quality Fix, Docs

Date: 2026-08-16 · Status: COMPLETE

## Tests (16, all passing)

| File | Coverage |
|---|---|
| `tests/test_events.py` | merge columns/IDs, no null merge keys, all 74 training events geocoded |
| `tests/test_data.py` | negative-sampling leakage contract (±3 d same-cell), monsoon-only negatives, dataset split counts (49/7/18) |
| `tests/test_parity.py` | predictor feature list == model features (45); window reconstruction == training features exactly; predictor runs on a real training window |
| `tests/test_api.py` | `/health`, static index, forecast response shape (live), **graceful degradation** (mocked weather failure → no fabricated data), coordinate validation |

## Data-quality fix discovered by tests

The tests exposed one real data bug: **Pareta row P13 (Okhimath-Rudraprayag, 103 killed,
Joshi & Kumar 2006) had no date**, leaving master row CB0147 with a null date.

Resolution (documented in `docs/event-merge-notes.md`): Khanduri #17 (Bhenti-Paundar,
Okhimath tehsil, 103 killed, damage text 422 animals + 820 houses) is the same event —
identical death toll, tehsil, and damage figures. Added to `MANUAL_MATCH` (`17: [13]`)
and the merge now falls back to the Khanduri date range (1998-08-11..19) when Pareta has
no date.

This changed the catalog 147 → 146 events (20 → 21 merged), so `src/events/remap_event_ids.py`
was written to re-key downstream artifacts (weather parquets, manifests, geocodes) and the
dataset/splits were regenerated. **The 74-event training set, all 45 features, and the split
composition are unchanged** (verified: 814 rows, 49/7/18). 52 unreferenced duplicate
negative parquets (stale names, not in the manifest) were removed; the manifest is
authoritative and the dataset is unchanged by that cleanup.

## Docs

- `README.md` refreshed: full pipeline, honest model results, API + dashboard usage,
  test command, reproduction steps.
- `docs/event-merge-notes.md`: K17/P13 merge rationale, updated counts.
- `reports/phase8-api.md`, `reports/phase9-frontend.md`, `reports/phase7-final-evaluation.md`.

## Remaining problems (unchanged, honestly reported)

- Model skill is weak: test PR-AUC 0.163 vs base rate 0.091; production precision at the
  natural event rate will be very low — use as a risk-scoring tool with human-in-the-loop.
- Validation set (7 positives) keeps thresholds noisy.
- No git repository yet (recommend `git init` + commit before further work).
