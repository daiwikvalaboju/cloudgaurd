from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.config import PROCESSED_DIR, REPORTS_DIR

FIG_DIR = REPORTS_DIR / "figures"
FIG_DIR.mkdir(exist_ok=True)

META = ["label", "event_id", "date", "year", "month", "location", "state", "lat", "lon", "sample_type"]


def load() -> pd.DataFrame:
    df = pd.read_csv(PROCESSED_DIR / "dataset_raw.csv")
    return df


def sep_stats(df: pd.DataFrame, feat: str) -> dict:
    a = df[df["label"] == 1][feat]
    b = df[df["label"] == 0][feat]
    if a.empty or b.empty:
        return {}
    return {
        "pos_mean": a.mean(), "neg_mean": b.mean(),
        "pos_med": a.median(), "neg_med": b.median(),
        "pos_std": a.std(), "neg_std": b.std(),
    }


def run() -> None:
    df = load()
    feats = [c for c in df.columns if c not in META]
    print(f"rows={len(df)}  cols={len(df.columns)}  features={len(feats)}")

    # --- 1. Class balance & temporal ---
    print("\n=== class balance ===")
    print(df["label"].value_counts().to_string())

    print("\n=== positives by year ===")
    print(df[df["label"] == 1].groupby("year")["event_id"].count().to_string())
    print("\n=== negatives by year ===")
    print(df[df["label"] == 0].groupby("year")["event_id"].count().to_string())

    # --- 2. Missing / constant / dup features ---
    print("\n=== missing values per feature ===")
    miss = df[feats].isna().sum()
    print((miss[miss > 0].to_string() or "none"))
    print("\n=== near-constant features (std==0) ===")
    const = df[feats].std() == 0
    print(const[const].index.to_list() if const.any() else "none")

    # --- 3. Univariate separation (Cohen's d) ---
    print("\n=== top features by |Cohen's d| (pos vs neg) ===")
    rows = []
    for f in feats:
        s = sep_stats(df, f)
        if not s or s["pos_std"] + s["neg_std"] == 0:
            continue
        pooled = np.sqrt((s["pos_std"] ** 2 + s["neg_std"] ** 2) / 2)
        d = (s["pos_mean"] - s["neg_mean"]) / pooled if pooled else np.nan
        rows.append({"feature": f, "cohens_d": d, "pos_mean": s["pos_mean"], "neg_mean": s["neg_mean"]})
    ds = pd.DataFrame(rows).sort_values("cohens_d", key=lambda s: s.abs(), ascending=False)
    print(ds.head(20).to_string(index=False, float_format=lambda x: f"{x:8.3f}"))

    # --- 4. Spatial ---
    fig, ax = plt.subplots(figsize=(8, 8))
    pos = df[df["label"] == 1]
    neg = df[df["label"] == 0]
    ax.scatter(neg["lon"], neg["lat"], s=6, alpha=0.35, label="negatives", color="tab:blue")
    ax.scatter(pos["lon"], pos["lat"], s=30, alpha=0.85, label="positives", color="tab:red")
    ax.set_xlabel("longitude"); ax.set_ylabel("latitude")
    ax.set_title("Sample locations (positives vs negatives)")
    ax.legend()
    fig.tight_layout(); fig.savefig(FIG_DIR / "spatial.png", dpi=130)

    # --- 5. Feature-label correlation & feature-feature correlation ---
    corr_label = df[feats].corrwith(df["label"]).abs().sort_values(ascending=False)
    print("\n=== top |corr with label| ===")
    print(corr_label.head(15).to_string(float_format=lambda x: f"{x:.3f}"))

    C = df[feats].corr()
    print("\n=== pairs with |corr| > 0.95 ===")
    pairs = []
    for i, f1 in enumerate(C.columns):
        for j, f2 in enumerate(C.columns):
            if i < j and abs(C.iloc[i, j]) > 0.95:
                pairs.append((f1, f2, C.iloc[i, j]))
    if pairs:
        for p in sorted(pairs, key=lambda x: -abs(x[2])):
            print(f"   {p[0]:30s} ~ {p[1]:30s} r={p[2]:.3f}")
    else:
        print("   none")

    fig, ax = plt.subplots(figsize=(14, 12))
    im = ax.imshow(C.values, cmap="coolwarm", vmin=-1, vmax=1)
    ax.set_xticks(range(len(C.columns))); ax.set_yticks(range(len(C.columns)))
    ax.set_xticklabels(C.columns, rotation=90, fontsize=6)
    ax.set_yticklabels(C.columns, fontsize=6)
    fig.colorbar(im)
    fig.tight_layout(); fig.savefig(FIG_DIR / "feature_corr.png", dpi=120)

    # --- 6. Key feature distributions by class ---
    top = corr_label.head(8).index.tolist()
    n = len(top)
    fig, axes = plt.subplots(2, 4, figsize=(16, 6))
    for ax, f in zip(axes.ravel(), top):
        ax.hist(neg[f], bins=40, alpha=0.5, label="neg", color="tab:blue")
        ax.hist(pos[f], bins=40, alpha=0.5, label="pos", color="tab:red")
        ax.set_title(f)
        ax.legend(fontsize=7)
    fig.tight_layout(); fig.savefig(FIG_DIR / "key_features.png", dpi=130)

    # --- 7. Persist a summary markdown ---
    sep_rows = ds.head(25)[["feature", "cohens_d", "pos_mean", "neg_mean"]]
    out = ["# Phase 3 — EDA & Data Quality Report", "",
           f"- Dataset: `data/processed/dataset_raw.csv` · {len(df)} rows · {len(feats)} features",
           f"- Positives: {(df['label']==1).sum()} · Negatives: {(df['label']==0).sum()}",
           "", "## Class balance by year", "",
           df.groupby(["year", "label"]).size().unstack(fill_value=0).to_markdown(), "",
           "## Missing values", "",
           (miss[miss > 0].to_string() or "none"), "",
           "## Top 25 features by |Cohen's d| (pos vs neg)", "",
           sep_rows.to_markdown(index=False), "",
           "## Top 15 features by |corr with label|", "",
           corr_label.head(15).to_frame("|corr|").to_markdown(), "",
           "## Figures", "",
           "![spatial](figures/spatial.png)", "![feature_corr](figures/feature_corr.png)",
           "![key_features](figures/key_features.png)", ""]
    rep = REPORTS_DIR / "phase3-eda.md"
    rep.write_text("\n".join(out))
    print(f"\nwrote {rep}")


if __name__ == "__main__":
    run()
