from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from src.config import EVENTS_DIR, WEATHER_DIR


def _load_win(path: Path) -> pd.DataFrame:
    try:
        return pd.read_parquet(path)
    except Exception:
        return pd.DataFrame()


def _circular_diff(a_deg: float, b_deg: float) -> float:
    """Signed smallest circular difference (degrees) from a to b."""
    return float(((b_deg - a_deg + 180.0) % 360.0) - 180.0)


def rolling_max_sum(hours: pd.Series, window: int) -> float:
    if hours.empty:
        return 0.0
    return float(hours.rolling(window, min_periods=1).sum().max())


def _slope(y: pd.Series) -> float:
    x = np.arange(len(y))
    if len(y) < 3 or float(y.std()) == 0.0:
        return 0.0
    return float(np.polyfit(x, y, 1)[0])


def window_features(win: pd.DataFrame) -> dict:
    """Aggregate a [D-3, D-1] window into numeric features (no event-day leakage)."""
    f: dict[str, float] = {}
    if win.empty or len(win) < 2:
        return f

    p = win["precipitation"].astype(float)
    wet = p[p > 0.1]
    f["precip_total_72h"] = float(p.sum())
    f["precip_max_1h"] = float(p.max())
    f["precip_max_3h"] = rolling_max_sum(p, 3)
    f["precip_max_6h"] = rolling_max_sum(p, 6)
    f["precip_wet_hours"] = int((p > 0.1).sum())
    f["precip_intensity_wet"] = float(wet.mean()) if len(wet) else 0.0
    f["precip_hours_gt5mm"] = int((p > 5.0).sum())

    t = win["temperature_2m"].astype(float)
    f["temp_mean"] = float(t.mean())
    f["temp_max"] = float(t.max())
    f["temp_min"] = float(t.min())
    f["temp_diurnal_range"] = float(t.max() - t.min())

    rh = win["relative_humidity_2m"].astype(float)
    f["rh_mean"] = float(rh.mean())
    f["rh_max"] = float(rh.max())
    f["rh_min"] = float(rh.min())
    f["rh_hours_gt90"] = int((rh > 90).sum())

    td = win["dew_point_2m"].astype(float)
    f["dewpt_mean"] = float(td.mean())
    f["dewpt_max"] = float(td.max())
    f["dewpt_depression_mean"] = float((t - td).mean())

    ps = win["surface_pressure"].astype(float)
    f["pressure_mean"] = float(ps.mean())
    f["pressure_std"] = float(ps.std())
    f["pressure_trend_72h"] = float(np.polyfit(np.arange(len(ps)), ps, 1)[0]) if len(ps) > 2 else 0.0

    for name in ("cloud_cover", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high"):
        c = win[name].astype(float)
        f[f"{name}_mean"] = float(c.mean())
        f[f"{name}_max"] = float(c.max())
        f[f"hours_{name}_gt80"] = int((c > 80).sum())

    ws = win["wind_speed_10m"].astype(float)
    f["wind_speed_mean"] = float(ws.mean())
    f["wind_speed_max"] = float(ws.max())
    f["gust_max"] = float(win["wind_gusts_10m"].astype(float).max())

    wd = np.deg2rad(win["wind_direction_10m"].astype(float))
    x, y = np.cos(wd).mean(), np.sin(wd).mean()
    f["wind_dir_circular_mean"] = float(np.rad2deg(np.arctan2(y, x)) % 360)
    f["wind_dir_circular_std"] = float(np.sqrt(-2 * np.log(np.hypot(x, y)))) if np.hypot(x, y) > 0 else 0.0

    f["rh_x_lowcloud"] = float(rh.mean() * win["cloud_cover_low"].astype(float).mean() / 100.0)
    return f


def last_24h_features(win: pd.DataFrame) -> dict:
    f: dict[str, float] = {}
    if win.empty:
        return f
    last = win.iloc[-24:]
    p = last["precipitation"].astype(float)
    t = last["temperature_2m"].astype(float)
    rh = last["relative_humidity_2m"].astype(float)
    f["precip_total_24h"] = float(p.sum())
    f["precip_max_1h_24h"] = float(p.max())
    f["temp_mean_24h"] = float(t.mean())
    f["temp_max_24h"] = float(t.max())
    f["rh_mean_24h"] = float(rh.mean())
    f["rh_hours_gt90_24h"] = int((rh > 90).sum())
    return f


# ---------------------------------------------------------------------------
# v2 feature set (enhanced, physically motivated).
# Superset of v1: identical 45 features PLUS additional intensity / accumulation /
# tendency / variability / interaction features. Still only uses the 72 h window
# ending the day BEFORE the target date -> no event-day leakage, and only the 13
# IFS variables that are consistent between archive and live forecast.
# ---------------------------------------------------------------------------

def window_features_v2(win: pd.DataFrame) -> dict:
    """v1 window features + additional aggregation features (72 h window)."""
    f = window_features(win)
    if not f or len(win) < 72:
        return f

    p = win["precipitation"].astype(float)
    wet = p[p > 0.1]
    f["precip_max_2h"] = rolling_max_sum(p, 2)
    f["precip_max_4h"] = rolling_max_sum(p, 4)
    f["precip_max_12h"] = rolling_max_sum(p, 12)
    f["precip_total_6h"] = float(p.iloc[-6:].sum())
    f["precip_total_12h"] = float(p.iloc[-12:].sum())
    f["precip_total_48h"] = float(p.iloc[-48:].sum())
    f["precip_90pct"] = float(p.quantile(0.9))
    f["precip_frac_last24h"] = float(p.iloc[-24:].sum()) / (float(p.sum()) + 1e-6)
    f["precip_intensity_wet_last24h"] = float(wet.iloc[-24:].mean()) if len(wet.iloc[-24:]) else 0.0
    f["precip_wet_hours_last24h"] = int((p.iloc[-24:] > 0.1).sum())
    f["precip_gt5mm_hours_last24h"] = int((p.iloc[-24:] > 5.0).sum())

    t = win["temperature_2m"].astype(float)
    f["temp_std"] = float(t.std())
    f["temp_trend_72h"] = _slope(t)
    f["temp_max_last24h"] = float(t.iloc[-24:].max())
    f["temp_min_last24h"] = float(t.iloc[-24:].min())
    f["temp_diurnal_range_24h"] = float(t.iloc[-24:].max() - t.iloc[-24:].min())
    f["temp_change_24h"] = float(t.iloc[-24:].mean() - t.iloc[:-24].mean())

    rh = win["relative_humidity_2m"].astype(float)
    f["rh_std"] = float(rh.std())
    f["rh_mean_first48h"] = float(rh.iloc[:-24].mean())
    f["rh_build_24h"] = float(rh.iloc[-24:].mean() - rh.iloc[:-24].mean())
    f["rh_min_last24h"] = float(rh.iloc[-24:].min())
    f["rh_max_last24h"] = float(rh.iloc[-24:].max())

    td = win["dew_point_2m"].astype(float)
    depression = (t - td)
    f["dewpt_depression_min"] = float(depression.min())
    f["dewpt_depression_std"] = float(depression.std())
    f["dewpt_depression_mean_24h"] = float(depression.iloc[-24:].mean())
    f["dewpt_max_24h"] = float(td.iloc[-24:].max())

    ps = win["surface_pressure"].astype(float)
    pmsl = win["pressure_msl"].astype(float)
    f["pressure_min"] = float(ps.min())
    f["pressure_max"] = float(ps.max())
    f["pressure_range_72h"] = float(ps.max() - ps.min())
    f["pressure_trend_24h"] = _slope(ps.iloc[-24:])
    f["pressure_trend_48h"] = _slope(ps.iloc[-48:])
    f["pressure_drop_24h"] = float(ps.iloc[-24:].min() - ps.iloc[:1].iloc[0])
    f["pressure_msl_mean"] = float(pmsl.mean())
    f["pressure_msl_trend_72h"] = _slope(pmsl)

    cc = win["cloud_cover"].astype(float)
    f["cloud_cover_std"] = float(cc.std())
    f["cloud_cover_mean_first48h"] = float(cc.iloc[:-24].mean())
    f["cloud_cover_build_24h"] = float(cc.iloc[-24:].mean() - cc.iloc[:-24].mean())
    f["cloud_cover_max_6h"] = float(cc.rolling(6, min_periods=1).mean().max())
    f["hours_cloud_cover_gt80"] = int((cc > 80).sum())
    f["high_cloud_fraction"] = float(win["cloud_cover_high"].astype(float).mean()) / (float(cc.mean()) + 1e-6)
    f["low_cloud_fraction"] = float(win["cloud_cover_low"].astype(float).mean()) / (float(cc.mean()) + 1e-6)
    f["cloud_cover_high_std"] = float(win["cloud_cover_high"].astype(float).std())
    f["cloud_cover_mid_std"] = float(win["cloud_cover_mid"].astype(float).std())
    f["cloud_cover_low_std"] = float(win["cloud_cover_low"].astype(float).std())
    f["hours_cloud_cover_high_gt60"] = int((win["cloud_cover_high"].astype(float) > 60).sum())
    f["hours_cloud_cover_low_gt60"] = int((win["cloud_cover_low"].astype(float) > 60).sum())

    ws = win["wind_speed_10m"].astype(float)
    gust = win["wind_gusts_10m"].astype(float)
    f["wind_speed_std"] = float(ws.std())
    f["wind_speed_max_24h"] = float(ws.iloc[-24:].max())
    f["wind_speed_mean_last24h"] = float(ws.iloc[-24:].mean())
    f["wind_speed_mean_first48h"] = float(ws.iloc[:-24].mean())
    f["wind_speed_trend_24h"] = float(ws.iloc[-24:].mean() - ws.iloc[:-24].mean())
    f["gust_mean"] = float(gust.mean())
    f["gust_max_24h"] = float(gust.iloc[-24:].max())
    f["gust_excess"] = float(gust.max() - ws.max())

    wd = np.deg2rad(win["wind_direction_10m"].astype(float))
    def _circ_mean(v):
        x, y = np.cos(v).mean(), np.sin(v).mean()
        return float(np.rad2deg(np.arctan2(y, x)) % 360) if np.hypot(x, y) > 0 else 0.0
    f["wind_dir_mean_first48h"] = _circ_mean(wd[:-24])
    f["wind_dir_change_24h"] = _circular_diff(_circ_mean(wd[:-24]), _circ_mean(wd[-24:]))

    f["rh_x_cloud_total"] = float(rh.mean() * cc.mean() / 100.0)
    f["rh_x_precip"] = float(rh.mean() * p.sum())
    return f


def last_24h_features_v2(win: pd.DataFrame) -> dict:
    """v1 last-24h features + additional last-24h features."""
    f = last_24h_features(win)
    if not f or len(win) < 72:
        return f
    last = win.iloc[-24:]
    p = last["precipitation"].astype(float)
    f["precip_total_6h_24h"] = float(p.iloc[-6:].sum())
    f["precip_total_12h_24h"] = float(p.iloc[-12:].sum())
    return f


def build_dataset(out_csv: Path | None = None, feature_set: str = "v1") -> pd.DataFrame:
    pos_dir = WEATHER_DIR / "ifs"
    neg_dir = WEATHER_DIR / "ifs_neg"
    events = pd.read_csv(EVENTS_DIR / "master_events.csv")
    locs = pd.read_csv(EVENTS_DIR / "event_locations.csv")

    wf = window_features_v2 if feature_set == "v2" else window_features
    lf = last_24h_features_v2 if feature_set == "v2" else last_24h_features

    rows: list[dict] = []

    pos_manifest = pd.read_csv(WEATHER_DIR / "ifs_manifest.csv")
    for _, r in pos_manifest[pos_manifest["status"] == "ok"].iterrows():
        ev_id = r["event_id"]
        win = _load_win(pos_dir / f"{ev_id}.parquet")
        if len(win) < 24:
            continue
        ev = events[events["event_id"] == ev_id]
        if ev.empty:
            continue
        loc_row = locs[locs["event_id"] == ev_id]
        if loc_row.empty:
            continue
        f = wf(win.iloc[:72])
        f.update(lf(win.iloc[48:72]))
        if not f:
            continue
        f.update({
            "label": 1, "event_id": ev_id, "date": r["date"], "year": r["date"][:4],
            "month": int(r["date"][5:7]), "location": ev["location"].iloc[0],
            "state": ev["state"].iloc[0], "lat": loc_row["lat"].iloc[0], "lon": loc_row["lon"].iloc[0],
            "sample_type": "positive",
        })
        rows.append(f)

    if neg_dir.exists():
        neg_manifest = pd.read_csv(WEATHER_DIR / "ifs_neg_manifest.csv")
        ev_by_id = {r["event_id"]: r for _, r in events.iterrows()}
        for _, r in neg_manifest[neg_manifest["status"] == "ok"].iterrows():
            win = _load_win(neg_dir / f"{r['sample_id']}.parquet")
            if len(win) < 24:
                continue
            f = wf(win.iloc[:72])
            f.update(lf(win.iloc[48:72]))
            if not f:
                continue
            ev = ev_by_id.get(r["event_id"])
            f.update({
                "label": 0, "event_id": r["event_id"], "date": r["date"], "year": r["date"][:4],
                "month": int(r["date"][5:7]),
                "location": ev["location"] if ev is not None else "",
                "state": ev["state"] if ev is not None else "",
                "lat": r["lat"], "lon": r["lon"], "sample_type": "negative",
            })
            rows.append(f)

    df = pd.DataFrame(rows)
    # Columns: metadata first, then features (deterministic order).
    meta = ["label", "event_id", "date", "year", "month", "location", "state", "lat", "lon", "sample_type"]
    feat_cols = [c for c in df.columns if c not in meta]
    df = df[meta + sorted(feat_cols)]

    if out_csv is not None:
        out_csv = Path(out_csv)
        out_csv.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out_csv, index=False)

    pos = (df["label"] == 1).sum()
    print(f"dataset rows: {len(df)}  (positives={pos}, negatives={len(df)-pos})")
    print(f"feature columns ({feature_set}): {len(feat_cols)}")
    return df


if __name__ == "__main__":
    import sys
    feature_set = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in ("v1", "v2") else "v1"
    out = WEATHER_DIR / ".." / "processed" / (f"dataset_raw_{feature_set}.csv" if feature_set == "v2" else "dataset_raw.csv")
    build_dataset(out, feature_set=feature_set)
