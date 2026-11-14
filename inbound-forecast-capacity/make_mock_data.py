"""Generate the invented sample data used by this project.

Run once (the CSVs are already in data/). Fixed seed, so the output is the same
every time. All names, warehouses and numbers are made up.
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

DATA = Path(__file__).parent / "data"
random.seed(42)

WAREHOUSES = {"NTH": "North Hub", "EST": "East Hub", "STH": "South Hub"}
BUYERS = ["L. Brandt", "S. Okafor", "M. Rossi", "J. Novak", None]  # None = no buyer assigned
PO_TYPES = ["fix", "fix", "fix", "flex"]
WEEKS = ["2026-W48", "2026-W49", "2026-W50"]


def planned_purchase_events() -> pd.DataFrame:
    """Event log: every change to a planned purchase is a new row.

    Only the latest event per purchase is the current plan; op 'D' means the
    purchase was deleted.
    """
    rows = []
    t0 = datetime(2026, 11, 2, 8, 0)
    for n in range(1, 61):
        ref = f"PP{n:04d}"
        wh = random.choice(list(WAREHOUSES))
        week = random.choice(WEEKS)
        items = random.randrange(800, 9000, 50)
        big_share = random.choice([0, 0, 0.05, 0.1, 0.25])
        buyer = random.choice(BUYERS)
        po_type = random.choice(PO_TYPES)
        t = t0 + timedelta(hours=random.randint(0, 200))
        versions = random.choice([1, 1, 2, 3])
        for v in range(versions):
            if v > 0:  # later updates: quantity or week changes
                items = max(200, items + random.randrange(-2000, 2500, 50))
                if random.random() < 0.3:
                    week = random.choice(WEEKS)
                t += timedelta(hours=random.randint(2, 48))
            op = "S"
            if v == versions - 1 and random.random() < 0.08:
                op = "D"
            rows.append({
                "purchase_ref": ref,
                "occurred_at": t.isoformat(timespec="seconds"),
                "op": op,
                "warehouse": wh,
                "inbound_week": week,
                "total_items": items,
                "big_items": int(items * big_share),
                "buyer": buyer,
                "po_type": po_type,
            })
    return pd.DataFrame(rows).sort_values(["occurred_at", "purchase_ref"])


def warehouse_capacity() -> pd.DataFrame:
    """Daily receiving capacity per warehouse (Mon-Sat), weeks W48-W50."""
    base = {"NTH": (7800, 600), "EST": (8800, 650), "STH": (9500, 500)}
    rows = []
    start = date(2026, 11, 23)  # Monday of W48
    for wh, (cap, big_cap) in base.items():
        for d in range(21):
            day = start + timedelta(days=d)
            if day.weekday() == 6:  # Sunday: closed
                continue
            factor = 0.5 if day.weekday() == 5 else 1.0  # Saturday half shift
            rows.append({
                "warehouse": wh,
                "date": day.isoformat(),
                "capacity_items": int(cap * factor),
                "capacity_big_items": int(big_cap * factor),
            })
    return pd.DataFrame(rows)


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    planned_purchase_events().to_csv(DATA / "planned_purchase_events.csv", index=False)
    warehouse_capacity().to_csv(DATA / "warehouse_capacity.csv", index=False)
    pd.DataFrame(
        {"weekday": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
         "share": [0.20, 0.20, 0.19, 0.18, 0.15, 0.08]}
    ).to_csv(DATA / "day_profile.csv", index=False)
    print("Mock data written to", DATA)
