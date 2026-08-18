# Phase 3 — EDA & Data Quality Report

- Dataset: `data/processed/dataset_raw.csv` · 814 rows · 45 features
- Positives: 74 · Negatives: 740

## Class balance by year

|   year |   0 |   1 |
|-------:|----:|----:|
|   2017 |  60 |   6 |
|   2018 |  70 |   7 |
|   2019 | 130 |  13 |
|   2020 |  90 |   9 |
|   2021 | 140 |  14 |
|   2022 |  70 |   7 |
|   2023 | 140 |  14 |
|   2024 |  40 |   4 |

## Missing values

Series([], )

## Top 25 features by |Cohen's d| (pos vs neg)

| feature                     |   cohens_d |    pos_mean |    neg_mean |
|:----------------------------|-----------:|------------:|------------:|
| cloud_cover_high_max        |   0.661816 | 96.5135     | 81.9122     |
| cloud_cover_high_mean       |   0.604595 | 50.1503     | 34.4533     |
| cloud_cover_mean            |   0.527163 | 71.8566     | 59.1625     |
| hours_cloud_cover_gt80      |   0.477716 | 40.4054     | 30.2189     |
| hours_cloud_cover_high_gt80 |   0.431447 | 25.4865     | 17.5176     |
| rh_mean_24h                 |   0.42645  | 83.6053     | 78.7054     |
| cloud_cover_max             |   0.342508 | 99.2568     | 96.3878     |
| rh_hours_gt90_24h           |   0.340501 |  8.95946    |  6.92162    |
| temp_diurnal_range          |  -0.315497 |  8.34324    |  9.24054    |
| wind_dir_circular_std       |  -0.298884 |  1.42934    |  1.55993    |
| rh_x_lowcloud               |   0.293366 | 30.8708     | 25.1078     |
| cloud_cover_low_mean        |   0.293332 | 35.942      | 29.5883     |
| rh_min                      |   0.281735 | 59.7973     | 55.8419     |
| cloud_cover_low_max         |   0.271428 | 91.8649     | 84.9743     |
| precip_wet_hours            |   0.268013 | 22.1486     | 18.4973     |
| pressure_std                |  -0.265742 |  1.55788    |  1.70986    |
| pressure_trend_72h          |  -0.254835 | -0.00340608 |  0.00632669 |
| hours_cloud_cover_low_gt80  |   0.248721 | 14.6216     | 11.3514     |
| rh_max                      |   0.241816 | 96.8378     | 95.2        |
| rh_mean                     |   0.224069 | 81.3788     | 78.7611     |
| dewpt_depression_mean       |  -0.223206 |  3.61856    |  4.28023    |
| cloud_cover_mid_max         |   0.218119 | 90.2703     | 85.7811     |
| precip_total_24h            |   0.211688 |  9.52162    |  7.07243    |
| precip_max_1h_24h           |   0.195094 |  2.66757    |  1.95973    |
| cloud_cover_mid_mean        |   0.188489 | 35.497      | 31.8987     |

## Top 15 features by |corr with label|

|                             |    |corr| |
|:----------------------------|----------:|
| cloud_cover_high_mean       | 0.156883  |
| cloud_cover_high_max        | 0.147761  |
| cloud_cover_mean            | 0.137041  |
| hours_cloud_cover_gt80      | 0.128525  |
| hours_cloud_cover_high_gt80 | 0.116467  |
| rh_mean_24h                 | 0.109236  |
| rh_hours_gt90_24h           | 0.0988725 |
| temp_diurnal_range          | 0.088405  |
| wind_dir_circular_std       | 0.0854959 |
| cloud_cover_low_mean        | 0.0849162 |
| rh_x_lowcloud               | 0.0849088 |
| rh_min                      | 0.0772673 |
| cloud_cover_max             | 0.0752328 |
| pressure_std                | 0.0731278 |
| precip_wet_hours            | 0.0729647 |

## Figures

![spatial](figures/spatial.png)
![feature_corr](figures/feature_corr.png)
![key_features](figures/key_features.png)
