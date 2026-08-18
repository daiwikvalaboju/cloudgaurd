import pandas as pd

from src.config import EVENTS_DIR


def test_master_events_have_required_columns():
    df = pd.read_csv(EVENTS_DIR / "master_events.csv")
    for col in ("event_id", "source_papers", "date", "date_precision", "location", "state"):
        assert col in df.columns, f"missing column {col}"


def test_no_duplicate_event_ids():
    df = pd.read_csv(EVENTS_DIR / "master_events.csv")
    assert df["event_id"].is_unique


def test_no_nulls_in_merge_keys():
    df = pd.read_csv(EVENTS_DIR / "master_events.csv")
    assert df["event_id"].notna().all()
    assert df["date"].notna().all()


def test_geocoded_locations_cover_all_training_events():
    """All 2017+ (IFS-training-window) events must have coordinates."""
    events = pd.read_csv(EVENTS_DIR / "master_events.csv")
    locs = pd.read_csv(EVENTS_DIR / "event_locations.csv")
    training = events[events["date"].str[:4].astype(int) >= 2017]
    missing = set(training["event_id"]) - set(locs["event_id"])
    assert not missing, f"events without coordinates: {sorted(missing)}"


def test_event_locations_no_duplicate_ids():
    locs = pd.read_csv(EVENTS_DIR / "event_locations.csv")
    assert locs["event_id"].is_unique
