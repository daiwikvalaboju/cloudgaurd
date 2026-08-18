import pandas as pd

from src.config import PROCESSED_DIR, WEATHER_DIR


def test_no_negative_within_3days_of_same_cell_positive():
    """The negative-sampling contract: no negative within ±3 days of a same-cell
    positive event. Guards against leakage of the event signature into negatives."""
    neg = pd.read_csv(WEATHER_DIR / "ifs_neg_manifest.csv")
    neg = neg[neg["status"] == "ok"]
    pos = pd.read_csv(WEATHER_DIR / "ifs_manifest.csv")
    pos = pos[pos["status"] == "ok"]

    pos_dates = pd.to_datetime(pos["date"])
    violations = 0
    for _, n in neg.iterrows():
        d = pd.Timestamp(n["date"])
        for _, p in pos.iterrows():
            if abs(p["lat"] - n["lat"]) < 1e-6 and abs(p["lon"] - n["lon"]) < 1e-6:
                if abs((pd.Timestamp(p["date"]) - d).days) <= 3:
                    violations += 1
    assert violations == 0, f"found {violations} negatives within ±3d of a same-cell positive"


def test_negatives_are_monsoon_season_only():
    neg = pd.read_csv(WEATHER_DIR / "ifs_neg_manifest.csv")
    neg = neg[neg["status"] == "ok"]
    months = pd.to_datetime(neg["date"]).dt.month
    assert months.isin([6, 7, 8, 9]).all()


def test_modelling_splits_have_no_nulls():
    """The data the model actually sees must be complete.

    Nulls are tolerated only in `excluded`, which is never fed to a model. One
    excluded negative (CB0179, dated 2026-09-02) sits in the future and cannot
    have a complete 24-hour feature window; that is expected, and confining the
    assertion to train/val/test is what makes the check meaningful rather than
    hostage to unusable rows.
    """
    df = pd.read_csv(PROCESSED_DIR / "dataset_splits.csv")
    modelling = df[df["split"].isin(["train", "val", "test"])]
    nulls = modelling.isnull().sum()
    assert not nulls.any(), f"nulls in modelling splits: {dict(nulls[nulls > 0])}"


def test_splits_follow_the_generation_rule():
    """Splits must be reproducible from the year alone.

    This replaces a check on frozen counts (train 49 / val 7 / test 18). Those
    were a snapshot of a smaller catalog: the India-wide expansion added events
    inside the existing year ranges, giving 52/8/20. The rule never changed, so
    the rule — not last year's totals — is what the test pins down.
    """
    from src.data.split_data import SPLIT_BY_YEAR, assign_split

    df = pd.read_csv(PROCESSED_DIR / "dataset_splits.csv")

    # Every row lands where its year says it should.
    expected = df["year"].astype(int).map(assign_split)
    mismatched = df[df["split"] != expected]
    assert len(mismatched) == 0, f"{len(mismatched)} rows disagree with assign_split()"

    # The year column must agree with the date it came from.
    assert (df["year"].astype(int) == pd.to_datetime(df["date"]).dt.year).all()

    # Deterministic: assigning twice gives the same answer.
    assert df["year"].astype(int).map(assign_split).equals(expected)

    # The declared ranges are contiguous and non-overlapping.
    for name, (lo, hi) in SPLIT_BY_YEAR.items():
        years = set(df[df["split"] == name]["year"].astype(int))
        assert years, f"{name} split is empty"
        assert min(years) >= lo and max(years) <= hi, f"{name} holds years outside {lo}-{hi}"

    # Every split still carries positives, or metrics are meaningless.
    for name in ("train", "val", "test"):
        assert df[df["split"] == name]["label"].sum() > 0, f"{name} has no positive events"


def test_no_temporal_or_identity_leakage_between_splits():
    """No year, event or cell-day may straddle two splits."""
    import itertools

    df = pd.read_csv(PROCESSED_DIR / "dataset_splits.csv")
    modelling = df[df["split"].isin(["train", "val", "test"])]

    years = {name: set(g["year"]) for name, g in modelling.groupby("split")}
    for a, b in itertools.combinations(years, 2):
        assert not (years[a] & years[b]), f"{a} and {b} share years {years[a] & years[b]}"

    spread = modelling[modelling["label"] == 1].groupby("event_id")["split"].nunique()
    assert (spread == 1).all(), "an event appears in more than one split"

    # The same place on the same day must not be labelled both ways.
    cell = (modelling["lat"].round(3).astype(str) + "|"
            + modelling["lon"].round(3).astype(str) + "|" + modelling["date"].astype(str))
    positive_cells = set(cell[modelling["label"] == 1])
    negative_cells = set(cell[modelling["label"] == 0])
    assert not (positive_cells & negative_cells), "a cell-day is both positive and negative"
