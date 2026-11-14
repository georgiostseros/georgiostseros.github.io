"""Daily delivery-delay alert.

Flow (one run per morning, scheduled in production):
1. SQL: shipping notices still "SCHEDULED" whose delivery date has passed and
   where nothing has been received yet -> late deliveries.
2. Team report: one HTML email with every late delivery, worst first.
3. Supplier reminders: one email per late delivery to the supplier, buyer in
   BCC. Skipped for FCA (our carrier collects, so the team checks with the
   carrier) and for deliveries already reminded (history log).
4. Append every reminder to the history log so nobody is emailed twice.

Production version: an internal data warehouse, SMTP and Google Sheets.
This version: SQLite, CSV files and a file mailer, with invented data.
"""

from __future__ import annotations

import argparse
import html
import logging
import sqlite3
from datetime import date
from pathlib import Path

import pandas as pd

from mailer import FileMailer, SmtpMailer, build_message

BASE = Path(__file__).parent
DATA = BASE / "data"
OUTPUT = BASE / "output"

TEAM = "supplier-ops@halden-retail.example"
SENDER = "Supplier Operations - Halden Retail <supplier-ops@halden-retail.example>"

log = logging.getLogger("delays")

LATE_DELIVERIES_QUERY = """
SELECT
    sn.sn_id,
    po.po_number,
    po.order_id,
    po.brand,
    po.supplier_no,
    po.supplier_name,
    po.supplier_emails,
    po.buyer_email,
    po.warehouse,
    po.incoterm,
    sn.announced_items,
    sn.scheduled_delivery_date,
    CAST(julianday(:today) - julianday(sn.scheduled_delivery_date) AS INTEGER) AS days_late
FROM shipping_notices sn
JOIN purchase_orders po
  ON po.po_number = sn.po_number
LEFT JOIN goods_received gr
  ON gr.sn_id = sn.sn_id
WHERE sn.status = 'SCHEDULED'
  AND sn.scheduled_delivery_date < :today
  AND gr.sn_id IS NULL                      -- status not updated yet, but goods already in: not late
ORDER BY days_late DESC, po.warehouse, sn.sn_id
"""


def load_database(data: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    for table in ["purchase_orders", "shipping_notices", "goods_received"]:
        pd.read_csv(data / f"{table}.csv", dtype={"po_number": str}).to_sql(table, conn, index=False)
    return conn


def late_deliveries(conn: sqlite3.Connection, today: date) -> pd.DataFrame:
    df = pd.read_sql_query(LATE_DELIVERIES_QUERY, conn, params={"today": today.isoformat()})
    df["severity"] = pd.cut(df["days_late"], bins=[0, 2, 6, 10_000], labels=["1-2 days", "3-6 days", "7+ days"])
    return df


def plan_reminders(late: pd.DataFrame, log_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split late deliveries into supplier reminders to send and ones to skip, with the reason."""
    already = set(log_df["sn_id"].astype(int))
    late = late.copy()
    late["skip_reason"] = ""
    late.loc[late["incoterm"].str.upper() == "FCA", "skip_reason"] = "FCA: check with our carrier"
    late.loc[(late["skip_reason"] == "") & late["sn_id"].isin(already), "skip_reason"] = "Already reminded"
    return late[late["skip_reason"] == ""], late[late["skip_reason"] != ""]


def team_report_html(late: pd.DataFrame, skipped: pd.DataFrame, today: date) -> str:
    colours = {"1-2 days": "#FFF4CC", "3-6 days": "#FFE0B2", "7+ days": "#FFCDD2"}
    notes = dict(zip(skipped["sn_id"], skipped["skip_reason"]))
    head = ["Days late", "Warehouse", "Brand", "Order", "PO", "SN", "Items", "Planned", "Incoterm", "Supplier reminder"]
    rows = []
    for _, r in late.iterrows():
        reminder = notes.get(r["sn_id"], "Sent today")
        cells = [r["days_late"], r["warehouse"], r["brand"], r["order_id"], r["po_number"], r["sn_id"],
                 r["announced_items"], r["scheduled_delivery_date"], r["incoterm"], reminder]
        tds = "".join(f'<td style="padding:4px 8px;border:1px solid #ddd">{html.escape(str(c))}</td>' for c in cells)
        rows.append(f'<tr style="background:{colours[str(r["severity"])]}">{tds}</tr>')
    ths = "".join(f'<th style="padding:4px 8px;border:1px solid #ddd;background:#2B5BA8;color:#fff;text-align:left">{h}</th>'
                  for h in head)
    summary = (f"{len(late)} late deliveries ({int(late['announced_items'].sum())} items) on {today:%d.%m.%Y}. "
               f"Supplier reminders sent: {len(late) - len(skipped)}; to check by the team: {len(skipped)}.")
    return (f'<div style="font-family:Arial,sans-serif;font-size:13px">'
            f"<p><b>Daily delivery delays</b><br>{summary}</p>"
            f'<table style="border-collapse:collapse;font-size:13px"><tr>{ths}</tr>{"".join(rows)}</table>'
            f"<p style=\"color:#666\">Late = shipping notice still scheduled, delivery date passed, nothing received.</p></div>")


def supplier_reminder_html(r: pd.Series) -> str:
    planned = date.fromisoformat(r["scheduled_delivery_date"]).strftime("%d.%m.%Y")
    return (f'<div style="font-family:Arial,sans-serif;font-size:14px;line-height:1.5">'
            f"<p>Dear {html.escape(r['supplier_name'])} team,</p>"
            f"<p>The delivery for order <b>{r['order_id']}</b> (PO {r['po_number']}, shipping notice {r['sn_id']}, "
            f"{r['announced_items']} items) was announced for <b>{planned}</b> to our {r['warehouse']} warehouse, "
            f"but it has not arrived yet.</p>"
            f"<p>Please reply today with the new delivery date and the carrier's tracking details. "
            f"If the date changes, please also update the shipping notice.</p>"
            f"<p>Kind regards,<br>Supplier Operations - Halden Retail</p></div>")


def run(data: Path, today: date, mailer, log_csv: Path) -> dict:
    conn = load_database(data)
    late = late_deliveries(conn, today)
    if late.empty:
        log.info("No late deliveries today, no emails sent")
        return {"late": 0, "reminders": 0, "skipped": 0}

    log_df = pd.read_csv(log_csv) if log_csv.exists() else pd.DataFrame(columns=["sn_id", "po_number", "sent_to", "sent_on"])
    to_send, skipped = plan_reminders(late, log_df)

    mailer.send(build_message(SENDER, TEAM, f"Daily delivery delays {today:%d.%m.%Y}: {len(late)} late",
                              team_report_html(late, skipped, today)))

    new_log = []
    for _, r in to_send.iterrows():
        subject = f"Pending delivery {r['brand']} {r['order_id']} // SN {r['sn_id']}, announced for {r['scheduled_delivery_date']}"
        mailer.send(build_message(SENDER, r["supplier_emails"], subject, supplier_reminder_html(r),
                                  cc=TEAM, bcc=r["buyer_email"] if isinstance(r["buyer_email"], str) else "",
                                  reply_to=TEAM))
        new_log.append({"sn_id": r["sn_id"], "po_number": r["po_number"], "sent_to": r["supplier_emails"],
                        "sent_on": today.isoformat()})

    if new_log:
        pd.concat([log_df, pd.DataFrame(new_log)]).to_csv(log_csv, index=False)

    for _, r in skipped.iterrows():
        log.info("SN %s (%s, %d days late): no supplier email, %s", r["sn_id"], r["brand"], r["days_late"], r["skip_reason"])
    log.info("%d late deliveries | team report sent | %d supplier reminders | %d skipped",
             len(late), len(to_send), len(skipped))
    return {"late": len(late), "reminders": len(to_send), "skipped": len(skipped)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Daily delivery-delay alert.")
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--today", type=date.fromisoformat, default=date(2026, 11, 20),
                        help="Run date (YYYY-MM-DD); defaults to the sample data's date")
    parser.add_argument("--send", action="store_true", help="Send through SMTP instead of writing .eml files")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    mailer = SmtpMailer() if args.send else FileMailer(OUTPUT / "outbox")
    log_csv = args.data / "reminder_log.csv"
    if not args.send:  # demo run: keep the sample history unchanged
        OUTPUT.mkdir(exist_ok=True)
        demo_log = OUTPUT / "reminder_log.csv"
        demo_log.write_text(log_csv.read_text())
        log_csv = demo_log
    run(args.data, args.today, mailer, log_csv)


if __name__ == "__main__":
    main()
