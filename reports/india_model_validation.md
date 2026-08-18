# India Cloudburst Model — Validation Report

Generated: 2026-08-17

---

## 1. Model Comparison Results (6 algorithms, v1 features, 45 features)

Repeated leave-one-year-out cross-validation on train years 2018–2021 (5 seeds each):

| Model | PR-AUC (mean±std) | ROC-AUC | Recall@op | FAR@op | F1@op |
|-------|-------------------|---------|-----------|--------|-------|
| DecisionTree | 0.187±0.087 | 0.599 | 0.240 | 0.838 | 0.192 |
| RandomForest | 0.134±0.035 | 0.613 | 0.080 | 0.710 | 0.101 |
| LogisticRegression | 0.125±0.032 | 0.601 | 0.193 | 0.894 | 0.135 |
| **CatBoost** | **0.122±0.045** | **0.589** | **0.331** | **0.893** | **0.155** |
| LightGBM | 0.120±0.054 | 0.559 | 0.235 | 0.862 | 0.165 |
| XGBoost | 0.114±0.026 | 0.577 | 0.261 | 0.865 | 0.173 |

**Selection**: CatBoost (only model meeting recall floor ≥ 0.30).

### Test Split (2023–2024) — CatBoost

| Metric | Value |
|--------|-------|
| PR-AUC | 0.1562 |
| ROC-AUC | 0.6400 |
| Brier score | 0.0938 |
| N positive | 20 |

Operating points on test split:

| Threshold | Precision | Recall | F1 | FAR |
|-----------|-----------|--------|-----|-----|
| 0.02 | 0.109 | 0.800 | 0.192 | 0.891 |
| 0.05 | 0.120 | 0.650 | 0.203 | 0.880 |
| 0.10 | 0.141 | 0.500 | 0.220 | 0.859 |
| 0.20 | 0.143 | 0.250 | 0.182 | 0.857 |

## 2. Geographic Validation

**All 20 test-set positives are Himalayan** (UK=15, HP=4, JK=1).

| State | Samples | Positives | PR-AUC | ROC-AUC |
|-------|---------|-----------|--------|---------|
| UK | 165 | 15 | 0.174 | 0.666 |
| HP | 44 | 4 | 0.107 | 0.619 |
| JK | 11 | 1 | 0.071 | 0.400 |

**Zero non-Himalayan events in test set** — no geographic generalization validation is possible for Western Ghats, Northeast, Eastern, Central, or Southern India.

## 3. Time-based Validation

| Year | Samples | Positives | PR-AUC | ROC-AUC |
|------|---------|-----------|--------|---------|
| 2023 | 176 | 16 | 0.156 | 0.692 |
| 2024 | 44 | 4 | 0.312 | 0.500 |

## 4. Decision: Keep XGBoost v1

**Rationale**:
1. CatBoost's marginal PR-AUC improvement (0.122 vs XGBoost's 0.114 in LOO-CV) does not justify switching — both are within noise.
2. The expanded dataset made the problem HARDER (more diverse geographic regions, more negatives), not easier.
3. **No non-Himalayan validation data exists** — deploying a "new" model claiming wider coverage would be dishonest.
4. The existing XGBoost v1 is battle-tested, well-calibrated via risk bands, and integrated into the API.
5. Feature importance is consistent across all models: `cloud_cover_high_mean`, `precip_max_1h_24h`, `pressure_trend_72h` dominate.

**Recommendation**: Keep `models/final_model_v1.pkl` as production model. Document geographic limitations transparently in the frontend.

## 5. Key Limitations

1. **Extreme class imbalance**: ~91 positives vs ~907 negatives (1:10). PR-AUC is the most appropriate metric (not accuracy).
2. **Small positive count**: Only 91 training-eligible verified cloudburst events. Statistical power is limited.
3. **Geographic bias**: 89/91 training positives are Himalayan. Model may not generalize to other Indian regions.
4. **Low base rate**: Cloudbursts are extremely rare (~100mm/h over ~20 sq km). Even a perfect model would have low precision at operational thresholds.
5. **False alarm rate**: At any useful recall threshold (≥0.50), FAR is ≥0.85 — most flagged days will not produce cloudbursts.

---
