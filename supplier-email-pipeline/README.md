# Supplier email pipeline

Sends the right delivery email to each supplier in a few seconds instead of writing it by hand: **tickets → clean order sheet → the correct HTML email per incoterm, order type and warehouse → history log.**

> **Where it comes from.** At work I wrote both parts: a Python script that pulled "ready for delivery booking" tickets from Jira into a Google Sheet, and an Apps Script that built and sent the supplier emails from that sheet. The routing rules, draft-vs-send logic, buyer in BCC and the history log are from those scripts.
> **What's new in this rebuild:** cleaner email and order-ID parsing, templates in one table instead of one per warehouse, a duplicate-send warning, a check for unfilled placeholders, a Node preview and tests. Invented company (Halden Retail), suppliers and data; a mock ticket client instead of Jira. No company data, names or systems are included.

![Sample delivery email](docs/ORD-48213_delivery.png)

## How it works

```
tickets (Jira)                                   Google Sheet                         Gmail
──────────────                                   ────────────                         ─────
status = "Delivery & booking"  ──fetch_tickets.py──►  Orders tab  ──SendEmails.gs──►  draft or sent email
                                                       Templates tab                      │
                                                       Warehouses tab                     ▼
                                                                                  Emails_Sent tab (history)
```

**Step 1: `fetch_tickets.py` (Python)**
- Searches the tickets: project, status "Delivery & booking", type Order, oldest update first.
- Cleans the fields emails depend on:
  - supplier contacts like `Ingrid Moe (ingrid@x) + orders@x; orders@x` → `ingrid@x, orders@x`
  - order IDs like `ORD 48213` → `ORD-48213`
  - a missing buyer → `NO_BUYER`; the delivery week is calculated from the date
- Skips tickets without a valid supplier email and logs them.
- Rewrites the whole Orders tab (here: `data/orders_sheet.csv`), so it always matches the tickets.

**Step 2: `apps_script/` (Google Apps Script)**
- The user picks *Supplier emails → Email one order…* and enters an order ID.
- Routing, in this order:

| Condition | Email | Action |
|---|---|---|
| Incoterm **FCA** | Pick-up request (our carrier collects) | Sent |
| Order type **Order confirmation** | Order confirmation | Sent |
| Order type **Standard** | Delivery details + slot booking | **Draft**, so a person checks it first |
| Anything else | None | Stops and says why |

- The warehouse fills in its own address and slot-booking rules.
- CC to the team mailbox, BCC to the buyer, replies go to the team.
- Logs every email in *Emails_Sent* and warns before emailing the same order twice.
- `EmailCore.gs` has the logic with no Google calls, so it also runs in Node; `SendEmails.gs` has the Sheets and Gmail part.

## Run it

```bash
pip install -r requirements.txt
python fetch_tickets.py          # tickets -> data/orders_sheet.csv
node preview.js                  # same Apps Script logic -> output/*.html
python -m pytest -q              # 5 Python tests
node --test tests/email_core.test.js   # 6 JavaScript tests
```

Sample output:

```
INFO Order sheet rewritten: 4 order(s) ready for emails
ORD-48213  delivery      draft  -> ingrid.moe@fjordline.example, orders@fjordline.example
ORD-48220  confirmation  send   -> logistics@arcadia-kids.example, sales@arcadia-kids.example
ORD-48231  pickup        send   -> p.ruiz@moreno-denim.example
ORD-48240  delivery      draft  -> orders@kestrel-home.example
```

## Use it in Google Sheets

1. Create the tabs **Orders**, **Templates** (`Type | Html`), **Warehouses** (`Code | Name | Address | Booking`) and **Emails_Sent**.
2. Paste the HTML from `templates/` into *Templates* and `data/warehouses.csv` into *Warehouses*.
3. *Extensions → Apps Script*, add `EmailCore.gs` and `SendEmails.gs`, reload the sheet.

## Files

| File | What it is |
|---|---|
| `fetch_tickets.py`, `ticket_client.py` | Step 1: tickets to a clean order sheet (mock ticket client) |
| `apps_script/EmailCore.gs` | Routing, template filling, checks (pure JavaScript) |
| `apps_script/SendEmails.gs` | Sheets menu, Gmail draft/send, history log |
| `templates/` | HTML emails: delivery, confirmation, pick-up |
| `preview.js` | Runs the Apps Script logic in Node and writes the emails as HTML |
| `data/` | Invented tickets and warehouses |
| `tests/` | pytest + Node tests |
