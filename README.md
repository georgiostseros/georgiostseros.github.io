# Georgios Tseros · Supply Chain Operations, Automation & Analytics

Portfolio of the operations tools I build for my team (AI agents, a one-click control panel and earlier Python/SQL automations) and of how I track inbound KPIs and SLAs.

**Live page:** see the GitHub Pages link in this repository's "About" section.

## What's here

| Folder / file | What it is | Stack |
|---|---|---|
| `index.html` | AI Automation tab (opens by default): interactive demo of my Ops Control Panel, how the agents work, and how the automation evolved from scripts to AI | HTML · JavaScript |
| `analytics.html` | Analytics tab: supply chain KPI dashboard built from ~1,000 sample PO lines: KPI tiles (OTIF, delivery on promise, shipping notices, overdue POs), overall status, delivery trend, inbound forecast vs capacity, daily inbound check by shipping notice with follow-up list, supplier scorecard, FCA forwarder comparison; sample data downloadable as CSV | HTML · JavaScript (SVG charts) |
| [`supplier-email-pipeline/`](supplier-email-pipeline) | Tickets → clean order sheet → the right HTML supplier email per incoterm, order type and warehouse | Python · Apps Script |
| [`inbound-forecast-capacity/`](inbound-forecast-capacity) | Latest planned purchases → daily inbound per warehouse vs capacity, big items separately | SQL · Python · pandas |
| [`delivery-delay-alert/`](delivery-delay-alert) | Daily late-delivery report for the team and reminders to suppliers | SQL · Python |

`automation.html` only forwards to the main page, so older links keep working.

The code projects are rebuilt from scripts I wrote at work. Each README says what was original and what is new. The demo and dashboard pages use sample data. All companies, suppliers, tickets and purchase orders are invented; the real tools run on internal systems and are not published.

## Tools shown in the demo

Ordered as in the demo: purchase orders → supplier issues and returns → offers and product data → team workload. Some tools, like the PO status report, the credit notes and the team dashboard, also run automatically on a schedule.

| Tool | What it does |
|---|---|
| PO creation workflow | Creates the purchase orders, links and processes the tickets, and marks the supplier confirmation as pending, in one run |
| PO status report | Closes confirmed tickets, alerts the user when action is needed and sends supplier reminders, with a log of 1st and 2nd reminders |
| Delivery issue email | Processes a warehouse issue ticket and informs the supplier, with the right email for the problem category and warehouse location |
| Credit note and ticket | Creates the credit note and pushes the ticket directly to the accounting team, with the articles file formatted properly, attached and linked |
| Destruction ticket | Creates the destruction ticket for the responsible team, with the reason and evidence documented |
| Supplier return request | Creates the return ticket request for the warehouse, then emails the shipment details to the supplier |
| Offer file analyser | Checks EANs, prices, quantities and missing fields before upload |
| Article master data | Matches offer information, fixes error formatting and checks what is missing; missing data is listed, never guessed |
| Missing product data email | Drafts the supplier email for missing mandatory article data, depending on the article type and data category |
| Team workload dashboard | Workload, processing time and SLA per person, today or this week, so work can be rebalanced and the SLA kept on track |

## Contact

georgios.tseros@gmail.com · [LinkedIn](https://www.linkedin.com/in/georgios-tseros-96a40617b)
