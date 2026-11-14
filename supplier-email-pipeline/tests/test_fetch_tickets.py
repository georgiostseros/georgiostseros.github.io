import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fetch_tickets as ft  # noqa: E402
from ticket_client import MockTicketClient  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"


def test_clean_emails_handles_names_brackets_plus_and_semicolons():
    raw = "Ingrid Moe (Ingrid.Moe@fjordline.example) + orders@fjordline.example; orders@fjordline.example"
    assert ft.clean_emails(raw) == "ingrid.moe@fjordline.example, orders@fjordline.example"


def test_clean_emails_empty():
    assert ft.clean_emails(None) == ""
    assert ft.clean_emails("call the supplier") == ""


def test_clean_order_id():
    assert ft.clean_order_id("ORD 48213") == "ORD-48213"
    assert ft.clean_order_id(" ord48213 ") == "ORD-48213"


def test_search_filters_project_status_and_type():
    tickets = MockTicketClient(DATA / "tickets.json").search_issues("SUP", "Delivery & booking", "Order")
    keys = [t["key"] for t in tickets]
    assert "SUP-2105" not in keys      # other status
    assert "SUP-2106" not in keys      # other issue type
    assert keys == sorted(keys)        # ordered by update time


def test_build_sheet_columns_and_defaults():
    sheet = ft.build_sheet(MockTicketClient(DATA / "tickets.json"))
    assert list(sheet.columns) == ft.COLUMNS
    kestrel = sheet[sheet["Brand"] == "Kestrel Home"].iloc[0]
    assert kestrel["Buyer"] == "NO_BUYER"
    assert kestrel["Week"] == "CW48"
