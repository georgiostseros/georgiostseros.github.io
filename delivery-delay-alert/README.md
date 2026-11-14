# Daily delivery-delay alert

Every morning, finds the deliveries that should have arrived but haven't, emails the team one report, and asks each supplier for a new date. Nobody has to search for late deliveries by hand, and no supplier is chased twice.

> **Where it comes from.** At work I wrote a daily Python job that loaded the database credentials (stored encrypted), ran an inbound query, kept the shipping notices still "scheduled" with a delivery date in the past, and emailed the team an HTML report. Separately, I wrote an Apps Script that emailed suppliers about pending deliveries, skipping FCA orders and rows already emailed.
> **What's new in this rebuild:** the SQL (the production query was a colleague's, much larger inbound-deviations query; this one is new and only finds late deliveries), the "goods already received" check, severity colours, supplier reminders in the same Python run, and tests. Invented company (Halden Retail), suppliers and data; SQLite instead of the data warehouse, `.eml` files instead of sending. No company data, names or systems are included.

![Team report](docs/team_report.png)

## What it does

```
purchase orders ─┐
shipping notices ├─► SQL: late deliveries ─► team report (1 email, worst first)
goods received  ─┘                        └─► supplier reminders (1 per delivery)
                                                  skip FCA, skip already reminded
                                                  └─► history log
```

1. **Late deliveries (SQL).** A shipping notice is late when its status is still `SCHEDULED`, the planned date is before today, and nothing has been received against it. The last check matters: warehouse status updates can lag, and without it the team would chase deliveries that are already in.
2. **Team report.** One HTML email, sorted by days late and coloured 1–2 / 3–6 / 7+ days, showing what happened to each supplier reminder.
3. **Supplier reminders.** One email per late delivery: team in CC, buyer in BCC, replies to the team. Two cases are skipped and flagged in the report instead:
   - **FCA:** our carrier collects the goods, so the team checks with the carrier, not the supplier.
   - **Already reminded:** found in the history log.
4. **History log.** Every reminder is logged, so a second run on the same day sends nothing new.

## Core SQL

```sql
SELECT sn.sn_id, po.po_number, po.order_id, po.brand, po.warehouse, po.incoterm,
       sn.announced_items, sn.scheduled_delivery_date,
       CAST(julianday(:today) - julianday(sn.scheduled_delivery_date) AS INTEGER) AS days_late
FROM shipping_notices sn
JOIN purchase_orders po ON po.po_number = sn.po_number
LEFT JOIN goods_received gr ON gr.sn_id = sn.sn_id
WHERE sn.status = 'SCHEDULED'
  AND sn.scheduled_delivery_date < :today
  AND gr.sn_id IS NULL
ORDER BY days_late DESC
```

## Run it

```bash
pip install -r requirements.txt
python delay_alert.py                    # demo: emails written to output/outbox/*.eml
python delay_alert.py --today 2026-11-25
python -m pytest -q                      # 5 tests
```

To send real emails, set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER` and `SMTP_PASSWORD` as environment variables and add `--send`. Credentials never go in the code.

Sample output:

```
INFO SN 880106 (Lumen Watches, 10 days late): no supplier email, Already reminded
INFO SN 880104 (Moreno Denim, 7 days late): no supplier email, FCA: check with our carrier
INFO 5 late deliveries | team report sent | 3 supplier reminders | 2 skipped
```

## Files

| File | What it is |
|---|---|
| `delay_alert.py` | SQL, reminder rules, HTML emails, history log, command-line options |
| `mailer.py` | Builds MIME emails; `FileMailer` for demos, `SmtpMailer` for real sending |
| `data/` | Invented purchase orders, shipping notices, goods received, reminder history |
| `tests/` | 5 pytest checks: late rules, skip rules, no duplicates on re-run, CC/BCC, empty day |
