import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import forecast_capacity as fc  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"


def _events(tmp_path, rows):
    path = tmp_path / "events.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def test_latest_plan_keeps_last_version_drops_deleted_and_fills_buyer(tmp_path):
    base = {"warehouse": "NTH", "inbound_week": "2026-W48", "big_items": 0, "po_type": "fix"}
    rows = [
        {**base, "purchase_ref": "A", "occurred_at": "2026-11-01T08:00:00", "op": "S", "total_items": 100, "buyer": "X"},
        {**base, "purchase_ref": "A", "occurred_at": "2026-11-03T08:00:00", "op": "S", "total_items": 250, "buyer": None},
        {**base, "purchase_ref": "B", "occurred_at": "2026-11-01T08:00:00", "op": "S", "total_items": 300, "buyer": "Y"},
        {**base, "purchase_ref": "B", "occurred_at": "2026-11-02T08:00:00", "op": "D", "total_items": 300, "buyer": "Y"},
    ]
    plan = fc.latest_plan(fc.load_database(_events(tmp_path, rows)))
    assert list(plan["purchase_ref"]) == ["A"]          # B was deleted
    assert plan.loc[0, "total_items"] == 250            # latest version wins
    assert plan.loc[0, "buyer"] == "NO_BUYER"           # missing buyer filled


def test_split_into_days_keeps_weekly_total():
    weekly = pd.DataFrame([{"warehouse": "NTH", "inbound_week": "2026-W48", "items": 10000, "big_items": 500}])
    daily = fc.split_into_days(weekly, pd.read_csv(DATA / "day_profile.csv"))
    assert daily["date"].iloc[0] == "2026-11-23"       # Monday of W48
    assert len(daily) == 6
    assert abs(daily["forecast_items"].sum() - 10000) <= 3


def test_check_dates_align_stops_on_missing_capacity():
    daily = pd.DataFrame({"warehouse": ["NTH", "NTH"], "date": ["2026-11-23", "2026-11-24"]})
    capacity = pd.DataFrame({"warehouse": ["NTH"], "date": ["2026-11-23"]})
    with pytest.raises(ValueError, match="missing 1 date"):
        fc.check_dates_align(daily, capacity)


@pytest.mark.parametrize("value,expected", [(0.5, "OK"), (0.9, "WATCH"), (1.0, "WATCH"), (1.01, "OVER")])
def test_status_thresholds(value, expected):
    assert fc.status(value) == expected


def test_full_run_writes_reports(tmp_path):
    report = fc.run(DATA / "planned_purchase_events.csv", DATA / "warehouse_capacity.csv",
                    DATA / "day_profile.csv", tmp_path, start=date(2026, 11, 23), weeks=2)
    assert len(report) == 36                             # 3 warehouses x 2 weeks x 6 days
    assert (tmp_path / "forecast_vs_capacity.csv").exists()
    drivers = pd.read_csv(tmp_path / "overload_drivers.csv")
    assert not drivers.empty
