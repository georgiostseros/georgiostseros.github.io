"""Step 1 of the supplier email pipeline: tickets -> clean order sheet.

Pulls every order ticket that is ready for delivery booking, cleans the fields
the emails depend on, and rewrites the order sheet that the Apps Script reads.

Production version: Jira API -> Google Sheet tab (cleared and rewritten each run).
This version: mock ticket client -> data/orders_sheet.csv, with invented data.
"""

from __future__ import annotations

import argparse
import logging
import re
from datetime import date
from pathlib import Path

import pandas as pd

from ticket_client import MockTicketClient

BASE = Path(__file__).parent
DATA = BASE / "data"

PROJECT, STATUS, ISSUE_TYPE = "SUP", "Delivery & booking", "Order"
COLUMNS = ["Brand", "Order_ID", "POs", "Supplier_no", "Supplier_email", "Buyer", "Items",
           "Order_type", "Incoterm", "Buyer_email", "Delivery_date", "Warehouse", "Week"]

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

log = logging.getLogger("fetch")


def clean_emails(raw: str | None) -> str:
    """'Name (a@x.com) + b@x.com; c@x.com' -> 'a@x.com, b@x.com, c@x.com'.

    Suppliers' contact fields mix names, brackets, '+' and ';'. Mail tools need
    a plain comma-separated list, without duplicates.
    """
    found = EMAIL_RE.findall(raw or "")
    return ", ".join(dict.fromkeys(e.lower() for e in found))


def clean_order_id(raw: str) -> str:
    """'ORD 48213' / 'ORD-48213' / ' ord48213 ' -> 'ORD-48213'."""
    digits = re.sub(r"\D", "", raw)
    return f"ORD-{digits}"


def to_row(ticket: dict) -> dict:
    f = ticket["fields"]
    delivery = date.fromisoformat(f["delivery_date"])
    return {
        "Brand": f["brand"],
        "Order_ID": clean_order_id(f["order_id"]),
        "POs": f["pos"],
        "Supplier_no": f["supplier_no"],
        "Supplier_email": clean_emails(f["supplier_email"]),
        "Buyer": f["buyer"][0] if f["buyer"] else "NO_BUYER",
        "Items": int(f["items"]),
        "Order_type": f["order_type"],
        "Incoterm": f["incoterm"].upper(),
        "Buyer_email": f["buyer_email"] or "",
        "Delivery_date": delivery.isoformat(),
        "Warehouse": f["warehouse"],
        "Week": f"CW{delivery.isocalendar().week}",
    }


def build_sheet(client: MockTicketClient) -> pd.DataFrame:
    tickets = client.search_issues(PROJECT, STATUS, ISSUE_TYPE)
    rows = []
    for t in tickets:
        row = to_row(t)
        if not row["Supplier_email"]:
            log.warning("%s (%s): no valid supplier email, skipped", t["key"], row["Order_ID"])
            continue
        rows.append(row)
    return pd.DataFrame(rows, columns=COLUMNS)


def main() -> None:
    parser = argparse.ArgumentParser(description="Rewrite the order sheet from tickets.")
    parser.add_argument("--tickets", type=Path, default=DATA / "tickets.json")
    parser.add_argument("--sheet", type=Path, default=DATA / "orders_sheet.csv")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    sheet = build_sheet(MockTicketClient(args.tickets))
    sheet.to_csv(args.sheet, index=False)  # full rewrite, like clearing the tab first
    log.info("Order sheet rewritten: %d order(s) ready for emails", len(sheet))
    print(sheet[["Order_ID", "Brand", "Order_type", "Incoterm", "Warehouse", "Supplier_email"]].to_string(index=False))


if __name__ == "__main__":
    main()
