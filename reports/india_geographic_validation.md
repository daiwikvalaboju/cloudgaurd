# CloudGuard — Geographic Model Validation Report

Generated from actual event catalog data (`data/events/master_events.csv` + `event_locations.csv`).

---

## Executive Summary

The ML model is trained exclusively on **North Indian Himalayan events** (Uttarakhand, Himachal Pradesh, Jammu & Kashmir). There are **zero verified training events from any other region of India**. The forecast API accepts coordinates anywhere within the India bounding box, but geographic model validity extends only to the North Indian Himalayan belt.

---

## Event Catalog Coverage

| Metric | Count |
|---|---|
| Total verified events | 146 |
| Events with geocoded coordinates | 111 |
| Events with training weather data (2017+) | 74 |

---

## Events by State

| State | Total Events | Training Events (2017+) |
|---|---|---|
| Uttarakhand | 112 | 59 |
| Jammu & Kashmir | 19 | 5 |
| Himachal Pradesh | 15 | 10 |
| **Total** | **146** | **74** |

---

## Events by Region

| Region | Total Events | Training Events | Coverage Status |
|---|---|---|---|
| **North India** | 146 | 74 | **Sufficient for training** |
| Northeast India | 0 | 0 | Insufficient — no data |
| East India | 0 | 0 | Insufficient — no data |
| Central India | 0 | 0 | Insufficient — no data |
| West India | 0 | 0 | Insufficient — no data |
| South India | 0 | 0 | Insufficient — no data |

---

## Geographic Limitations

1. **All 146 training events** are from three North Indian Himalayan states (Uttarakhand, J&K, Himachal Pradesh).
2. **Zero events** exist from South, East, West, Central, or Northeast India.
3. The ML model learns **Himalayan monsoon cloudburst patterns**, which may not generalise to:
   - Coastal extreme rainfall (Chennai, Mumbai)
   - Northeast monsoon patterns (Tamil Nadu, Kerala)
   - Western disturbance patterns (Rajasthan, Gujarat)
   - Bay of Bengal cyclone-related rainfall (Odisha, West Bengal)
4. For locations outside the North Indian Himalayan belt, predictions are provided as **relative risk scores only**, with an explicit disclaimer on the forecast page.

---

## What This Means for the Platform

- **Forecast API**: Accepts any India coordinate (lat 6.5–37.5, lon 68–98). This is intentional — the weather pipeline works nationwide.
- **ML predictions**: Generated for any India coordinate, but geographic validity is **unverified** outside North India.
- **Transparency**: The forecast page, technology page, and API responses all state: "ML model validated primarily for the Indian Himalayan Region."
- **No false claims**: The platform does NOT claim nationwide validated prediction capability.

---

## Recommendation

Expanding to nationwide coverage requires:
1. Verified cloudburst/extreme-rainfall events from each region (authoritative sources: IMD, NDMA, State Disaster Management Authorities).
2. Sufficient positive events per region for meaningful training (minimum ~20–30 per region recommended).
3. Separate regional model evaluation where statistically meaningful.

This geographic validation report should be updated whenever new verified events are added to the catalog.
