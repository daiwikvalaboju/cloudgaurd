# Weather-Source Compatibility Report

Generated: 2026-08-17

---

## Weather Data Source

- **Model**: ECMWF IFS HRES (Integrated Forecasting System - High Resolution)
- **Provider**: Open-Meteo API (https://open-meteo.com)
- **Resolution**: ~9 km global grid
- **Variables**: 13 core atmospheric variables (temperature, humidity, pressure, wind components, precipitation, cloud cover,CAPE, etc.)
- **Coverage**: Global — all longitudes and latitudes

## Regional Compatibility

| Region | Events | ECMWF IFS Coverage | Notes |
|--------|--------|-------------------|-------|
| Himalayan (UK, JK, HP, LA) | 166 verified | Full | Primary training region. High-altitude terrain effects at 9km may underresolve narrow valleys. |
| Western Ghats (KL, MH, GA) | 3 verified, 5 unconfirmed | Full | Orographic rainfall well-captured at 9km. |
| Northeast (ML, AS, SK, AR, NL) | 7 unconfirmed | Full | Complex terrain; 9km may underresolve local effects. |
| Eastern (OD, WB, BR, JH) | 4 unconfirmed | Full | Plains — well-resolved. |
| Central (MP, CG) | 2 unconfirmed | Full | Plains — well-resolved. |
| Northern (DL, PB, HR, RJ) | 4 unconfirmed | Full | Plains — well-resolved. |
| Southern (TN, KA) | 3 unconfirmed | Full | Coastal/plains — well-resolved. |

## Key Findings

1. **No regional gaps**: ECMWF IFS HRES provides complete coverage for all 23 states/UTs in the dataset.
2. **Same model for training and inference**: The pipeline uses the same ECMWF IFS model for both historical feature extraction and live forecasting, ensuring consistency.
3. **Terrain limitations**: At 9km resolution, narrow Himalayan valleys and complex Western Ghats terrain may have sub-grid effects not captured. This is a known limitation of global NWP models.
4. **Historical reanalysis**: For events dating back to 1970, ECMWF ERA5 reanalysis (also available via Open-Meteo) can provide consistent historical weather data.

## Recommendation

No changes needed to the weather data pipeline. The current ECMWF IFS HRES via Open-Meteo is compatible with all regions in the expanded India dataset.

---
