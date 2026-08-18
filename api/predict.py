from __future__ import annotations

import pickle
from pathlib import Path

import pandas as pd

from src.config import MODELS_DIR
from src.data.build_dataset import last_24h_features, window_features

RISK_BANDS = [
    # (threshold, label, advice)  -- thresholds from validation tuning (Phase 7)
    (0.08, "CLOUDBURST WARNING", "High relative risk for the target date. Verify with IMD "
     "bulletins before acting; expect high false-alarm rate."),
    (0.01, "ELEVATED WATCH", "Elevated relative risk (model max-recall threshold). Monitor "
     "next-day forecasts closely."),
    (0.0, "LOW", "No elevated model signal for the target date."),
]


class RiskPredictor:
    def __init__(self, model_path: Path = MODELS_DIR / "final_model.pkl") -> None:
        with open(model_path, "rb") as fh:
            payload = pickle.load(fh)
        self.model = payload["model"]
        self.features = list(payload["features"])
        self.threshold_f1 = payload.get("threshold_f1")
        self.threshold_recall = payload.get("threshold_recall0.7")
        self.threshold_max_recall = payload.get("threshold_max_recall")

    def features_from_window(self, win: pd.DataFrame) -> pd.Series | None:
        f = window_features(win.iloc[:72])
        f.update(last_24h_features(win.iloc[48:72]))
        if not f:
            return None
        # align to training feature order (fill missing with 0, like the pipeline does)
        row = pd.Series(0.0, index=self.features)
        for k, v in f.items():
            if k in row.index:
                row[k] = v
        return row

    def predict_day(self, win: pd.DataFrame) -> dict:
        feat = self.features_from_window(win)
        if feat is None:
            raise ValueError("insufficient window for feature construction")
        p = float(self.model.predict_proba(feat.to_frame().T)[0, 1])
        for thr, label, advice in RISK_BANDS:
            if p >= thr:
                band = {"level": label, "advice": advice, "threshold": thr}
                break
        return {"probability": round(p, 4), "band": band}

    def predict_days(self, windows: list[dict]) -> list[dict]:
        out = []
        for w in windows:
            try:
                r = self.predict_day(w["window"])
                out.append({"date": w["date"], **r})
            except (ValueError, KeyError) as e:
                out.append({"date": w["date"], "error": f"feature construction failed: {e}"})
        return out
