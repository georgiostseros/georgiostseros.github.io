# Inbound forecast vs warehouse capacity

Answers one question every week: **will the planned inbound fit into each warehouse, day by day, for the next two weeks?** If not, it lists the purchases behind the overload, so the team knows which buyer to call to reschedule.

> **Where it comes from.** At work I wrote two scripts: one pulled the latest planned purchases (items and big items per week) from the data lake, the other pushed the daily inbound forecast into each warehouse's capacity plan in Google Sheets, only if the dates matched. The capacity comparison itself happened in the sheet.
> **What's new in this rebuild:** the capacity comparison, the OK / WATCH / OVER flags and the list of purchases behind each overload now run in code. Invented data, SQLite instead of the data lake, CSV files instead of Google Sheets. No company data, names or systems are included.

## What it does

```
planned purchase events ──► latest version per purchase (SQL, ROW_NUMBER)
                         ──► items + big items per warehouse and week
                         ──► split into days (Mon–Sat profile)
                         ──► check the capacity plan covers every date
                         ──► forecast vs capacity per day: OK / WATCH / OVER
                         ──► top purchases behind each overloaded week
```

1. **Current plan from an event log.** Every change to a planned purchase is a new event. The query keeps only the latest one per purchase and drops deleted purchases. A missing buyer becomes `NO_BUYER`, so it still shows up in the report.
2. **Weekly totals** per warehouse: number of purchases, items and big items (bulky goods have their own, smaller capacity).
3. **Daily split** with a weekday profile (`data/day_profile.csv`).
4. **Safety check.** If the capacity plan is missing any forecast date, the run stops instead of comparing the wrong days.
5. **Comparison.** Utilisation ≥ 90% is `WATCH`, above 100% is `OVER`, for items and for big items separately.
6. **Drivers.** For every overloaded week, the 3 largest purchases, ranked by items or by big items depending on what is over.

## Core SQL

```sql
SELECT purchase_ref, warehouse, inbound_week, total_items, big_items,
       COALESCE(buyer, 'NO_BUYER') AS buyer, po_type
FROM (
    SELECT e.*,
           ROW_NUMBER() OVER (PARTITION BY purchase_ref ORDER BY occurred_at DESC) AS seqnum
    FROM planned_purchase_events e
) latest
WHERE seqnum = 1 AND op = 'S'
```

## Run it

```bash
pip install -r requirements.txt
python forecast_capacity.py                      # 2 weeks from 2026-11-23
python forecast_capacity.py --start 2026-11-30 --weeks 1
python -m pytest -q
```

## Sample output

```
INFO Latest plan: 57 active purchases; horizon 2026-W48, 2026-W49
WARNING EST 2026-11-30 Mon: 9510 items vs 8800 capacity (108%) OVER
WARNING EST 2026-12-01 Tue: 9510 items vs 8800 capacity (108%) OVER
WARNING EST 2026-11-30 Mon: 1307 big items vs 650 capacity (201%) OVER
WARNING NTH 2026-11-30 Mon: 7270 items vs 7800 capacity (93%) WATCH
...
INFO Done: 36 warehouse-days checked | items {'OK': 30, 'OVER': 3, 'WATCH': 3} | big items {'OK': 23, 'OVER': 9, 'WATCH': 4}
```

`output/overload_drivers.csv` (first rows):

| warehouse | inbound_week | over_on | purchase_ref | buyer | po_type | total_items | big_items |
|---|---|---|---|---|---|---|---|
| EST | 2026-W49 | big items | PP0040 | L. Brandt | flex | 8550 | 2137 |
| EST | 2026-W49 | big items | PP0052 | NO_BUYER | fix | 6150 | 1537 |
| EST | 2026-W49 | items | PP0051 | NO_BUYER | flex | 8250 | 0 |

Reading it: East Hub's week 49 is over on both items and big items, and one flexible purchase (PP0040) drives most of the big-item load, so it's the first candidate to move.

## Files

| File | What it is |
|---|---|
| `forecast_capacity.py` | The pipeline (SQL + pandas, command-line options, logging) |
| `make_mock_data.py` | Generates the invented sample data (fixed seed) |
| `data/` | Planned-purchase events, daily capacity per warehouse, weekday profile |
| `tests/` | 8 pytest checks: latest-version logic, daily split, date check, thresholds, full run |
