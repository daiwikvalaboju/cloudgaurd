"""Train/inference feature parity: reconstructing features from a training
window must reproduce the dataset features EXACTLY (the API uses this path)."""
import pandas as pd

from api.predict import RiskPredictor
from src.config import MODELS_DIR, PROCESSED_DIR, WEATHER_DIR
from src.data.build_dataset import last_24h_features, window_features

META = {"label", "event_id", "date", "year", "month", "location", "state",
        "lat", "lon", "sample_type", "split"}


def test_predictor_model_matches_saved_features():
    p = RiskPredictor()
    assert len(p.features) == 45


def test_window_reconstruction_matches_training_features():
    df = pd.read_csv(PROCESSED_DIR / "dataset_splits.csv")
    pos = df[df["label"] == 1].head(10)
    for _, r in pos.iterrows():
        win = pd.read_parquet(WEATHER_DIR / "ifs" / f"{r['event_id']}.parquet").iloc[:72]
        f = window_features(win)
        f.update(last_24h_features(win.iloc[48:72]))
        for k in f:
            if k in META:
                continue
            assert k in df.columns, k
            assert abs(f[k] - r[k]) < 1e-9, f"{r['event_id']} {k} differs"


def test_predictor_runs_on_training_window():
    df = pd.read_csv(PROCESSED_DIR / "dataset_splits.csv")
    p = RiskPredictor()
    ev = df[df["label"] == 1]["event_id"].iloc[0]
    win = pd.read_parquet(WEATHER_DIR / "ifs" / f"{ev}.parquet").iloc[:72]
    feat = p.features_from_window(win)
    assert feat is not None and len(feat) == 45
    out = p.predict_day(win)
    assert 0.0 <= out["probability"] <= 1.0
    assert out["band"]["level"] in ("LOW", "ELEVATED WATCH", "CLOUDBURST WARNING")
