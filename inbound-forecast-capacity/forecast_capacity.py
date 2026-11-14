"""Inbound forecast vs warehouse capacity.

Flow:
1. Load the planned-purchase event log. Every change to a purchase is a new
   event, so take only the latest event per purchase (ROW_NUMBER) and drop
   deleted ones. A missing buyer becomes "NO_BUYER".
2. Sum expected items and big items per warehouse and inbound week.
3. Split each week into days with a weekday profile (Mon-Sat).
4. Check that the capacity plan covers every forecast date before comparing
   (the same safeguard as the original script: no write if dates don't line up).
5. Compare forecast vs capacity per day, flag WATCH / OVER, and list the
   purchases behind each overloaded week, so the team knows who to call to
   reschedule.

Production version: a data lake (Trino) and Google Sheets.
This version: SQLite and CSV files, with invented data.
"""

from __future__ import annotations

import argparse
import logging
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

BASE = Path(__file__).parent
DATA = BASE / "data"
OUTPUT = BASE / "output"

WATCH_LEVEL = 0.90  # 90% of capacity or more: watch
OVER_LEVEL = 1.00   # above 100%: overloaded

log = logging.getLogger("forecast")

LATEST_PLAN_QUERY = """
SELECT
    purchase_ref,
    warehouse,
    inbound_week,
    total_items,
    big_items,
    COALESCE(buyer, 'NO_BUYER') AS buyer,
    po_type
FROM (
    SELECT
        e.*,
        ROW_NUMBER() OVER (PARTITION BY purchase_ref ORDER BY occurred_at DESC) AS seqnum
    FROM planned_purchase_events e
) latest
WHERE seqnum = 1
  AND op = 'S'
ORDER BY inbound_week, warehouse, purchase_ref
"""

WEEKLY_QUERY = """
SELECT
    warehouse,
    inbound_week,
    COUNT(*)          AS purchases,
    SUM(total_items)  AS items,
    SUM(big_items)    AS big_items
FROM latest_plan
GROUP BY warehouse, inbound_week
ORDER BY inbound_week, warehouse
"""


def load_database(events_csv: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    pd.read_csv(events_csv).to_sql("planned_purchase_events", conn, index=False)
    return conn


def latest_plan(conn: sqlite3.Connection) -> pd.DataFrame:
    """Current plan: latest version of each purchase, deleted ones removed."""
    plan = pd.read_sql_query(LATEST_PLAN_QUERY, conn)
    plan.to_sql("latest_plan", conn, index=False, if_exists="replace")
    return plan


def week_monday(iso_week: str) -> date:
    """'2026-W48' -> Monday of that ISO week."""
    year, week = iso_week.split("-W")
    return date.fromisocalendar(int(year), int(week), 1)


def split_into_days(weekly: pd.DataFrame, profile: pd.DataFrame) -> pd.DataFrame:
    """Spread each week's items over Mon-Sat using the weekday profile."""
    shares = dict(zip(profile["weekday"], profile["share"]))
    if abs(sum(shares.values()) - 1) > 0.001:
        raise ValueError("Day profile shares must add up to 1")
    order = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    rows = []
    for _, w in weekly.iterrows():
        monday = week_monday(w["inbound_week"])
        for i, day in enumerate(order):
            rows.append({
                "warehouse": w["warehouse"],
                "inbound_week": w["inbound_week"],
                "date": (monday + timedelta(days=i)).isoformat(),
                "weekday": day,
                "forecast_items": round(w["items"] * shares[day]),
                "forecast_big_items": round(w["big_items"] * shares[day]),
            })
    return pd.DataFrame(rows)


def check_dates_align(daily: pd.DataFrame, capacity: pd.DataFrame) -> None:
    """Stop if the capacity plan is missing any forecast date for a warehouse."""
    need = set(zip(daily["warehouse"], daily["date"]))
    have = set(zip(capacity["warehouse"], capacity["date"]))
    missing = sorted(need - have)
    if missing:
        raise ValueError(f"Capacity plan is missing {len(missing)} date(s), e.g. {missing[:3]}")


def status(utilisation: float) -> str:
    if utilisation > OVER_LEVEL:
        return "OVER"
    if utilisation >= WATCH_LEVEL:
        return "WATCH"
    return "OK"


def compare(daily: pd.DataFrame, capacity: pd.DataFrame) -> pd.DataFrame:
    report = daily.merge(capacity, on=["warehouse", "date"], how="left")
    report["utilisation"] = (report["forecast_items"] / report["capacity_items"]).round(3)
    report["big_utilisation"] = (
        report["forecast_big_items"] / report["capacity_big_items"]
    ).round(3)
    report["status"] = report["utilisation"].map(status)
    report["big_status"] = report["big_utilisation"].map(status)
    return report


def drivers_of_overload(report: pd.DataFrame, plan: pd.DataFrame, top: int = 3) -> pd.DataFrame:
    """Largest purchases in every warehouse-week with at least one OVER day.

    Ranked by total items when the week is over on items, and by big items when
    it is over on big items, so the list shows what to reschedule first.
    """
    cols = ["warehouse", "inbound_week", "over_on", "purchase_ref", "buyer",
            "po_type", "total_items", "big_items"]
    parts = []
    for flag, measure, label in [("status", "total_items", "items"),
                                 ("big_status", "big_items", "big items")]:
        weeks = report.loc[report[flag] == "OVER", ["warehouse", "inbound_week"]].drop_duplicates()
        if weeks.empty:
            continue
        cand = plan.merge(weeks, on=["warehouse", "inbound_week"])
        cand = cand[cand[measure] > 0].sort_values(measure, ascending=False)
        top_rows = cand.groupby(["warehouse", "inbound_week"]).head(top).assign(over_on=label)
        parts.append(top_rows)
    if not parts:
        return pd.DataFrame(columns=cols)
    out = pd.concat(parts)
    return out.sort_values(["inbound_week", "warehouse", "over_on"])[cols].reset_index(drop=True)


def run(events_csv: Path, capacity_csv: Path, profile_csv: Path, output: Path,
        start: date, weeks: int = 2) -> pd.DataFrame:
    conn = load_database(events_csv)
    plan = latest_plan(conn)
    weekly = pd.read_sql_query(WEEKLY_QUERY, conn)

    horizon = {f"{(start + timedelta(weeks=i)).isocalendar().year}-W"
               f"{(start + timedelta(weeks=i)).isocalendar().week:02d}" for i in range(weeks)}
    weekly = weekly[weekly["inbound_week"].isin(horizon)]
    log.info("Latest plan: %d active purchases; horizon %s", len(plan), ", ".join(sorted(horizon)))

    daily = split_into_days(weekly, pd.read_csv(profile_csv))
    capacity = pd.read_csv(capacity_csv)
    check_dates_align(daily, capacity)
    report = compare(daily, capacity)

    output.mkdir(parents=True, exist_ok=True)
    report.to_csv(output / "forecast_vs_capacity.csv", index=False)
    drivers = drivers_of_overload(report, plan)
    drivers.to_csv(output / "overload_drivers.csv", index=False)

    for _, r in report.iterrows():
        if r["status"] != "OK":
            log.warning("%s %s %s: %d items vs %d capacity (%.0f%%) %s",
                        r["warehouse"], r["date"], r["weekday"], r["forecast_items"],
                        r["capacity_items"], r["utilisation"] * 100, r["status"])
        if r["big_status"] != "OK":
            log.warning("%s %s %s: %d big items vs %d capacity (%.0f%%) %s",
                        r["warehouse"], r["date"], r["weekday"], r["forecast_big_items"],
                        r["capacity_big_items"], r["big_utilisation"] * 100, r["big_status"])
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Inbound forecast vs warehouse capacity.")
    parser.add_argument("--events", type=Path, default=DATA / "planned_purchase_events.csv")
    parser.add_argument("--capacity", type=Path, default=DATA / "warehouse_capacity.csv")
    parser.add_argument("--profile", type=Path, default=DATA / "day_profile.csv")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--start", type=date.fromisoformat, default=date(2026, 11, 23),
                        help="Any day in the first forecast week (YYYY-MM-DD)")
    parser.add_argument("--weeks", type=int, default=2)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    report = run(args.events, args.capacity, args.profile, args.output, args.start, args.weeks)
    log.info("Done: %d warehouse-days checked | items %s | big items %s", len(report),
             report["status"].value_counts().to_dict(), report["big_status"].value_counts().to_dict())


if __name__ == "__main__":
    main()
