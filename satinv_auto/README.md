# SatTrack Automatic: Satellite Component Inventory & Quality Management

## 1. How to run
Needs Python 3.9 or newer, and internet (for the 3 scanner/label libraries).

    cd satinv
    python -m venv venv
    venv\Scripts\activate            (Windows)
    source venv/bin/activate         (Mac / Linux)
    pip install -r requirements.txt
    python app.py

Open http://127.0.0.1:5001

| Username | Password  | Can do |
|----------|-----------|--------|
| admin    | admin123  | Everything, including users |
| store    | store123  | Components, stock, dispatch |
| qc       | qc123456  | Inspections and NCRs |
| viewer   | viewer123 | View only |

These are public demo passwords. Change all four under Account before anyone else uses it.
The sample parts and suppliers are fictional. Delete `sattrack.db` to reset the data.

## 2. Project structure

    app.py               starts the server
    database.py          database connection and demo data
    schema.sql           database tables
    helpers.py           login, roles, input validation
    automation.py        background automatic checks
    routes/auth.py       login and users
    routes/inventory.py  components, stock in/out, scan lookup
    routes/quality.py    QC inspection and NCR
    routes/dispatch.py   dispatch orders
    routes/alerts.py     stock, expiry, dispatch, quality alerts
    templates/index.html web page
    static/css/style.css design
    static/js/core.js    shared functions, CSV export
    static/js/scanner.js camera, photo and USB scanning
    static/js/labels.js  QR code and barcode labels
    static/js/pages.js   all screens
    static/js/main.js    login, navigation, alert checking
    tests/test_app.py    automated tests

Flow: Browser (HTML/CSS/JS) -> Flask REST API -> SQLite

## 3. Scanning
* Stock page -> "QR + Barcode" -> print the label. Both contain the lot code, e.g. LOT-000001.
* Camera: laptop webcam works at http://127.0.0.1:5001.
* USB scanner: click the code box and scan (the scanner must send Enter).
* Photo: upload a clear picture of a label.
* Supplier barcodes are not mapped to lots. Stick a SatTrack label on each received batch.
* Phones: this setup only accepts connections from the same computer. To use phones, deploy on a
  server with HTTPS (browsers require HTTPS for live camera access) and use a production
  server (e.g. waitress) instead of `python app.py`.

## 4. Workflow
Add component -> Receive stock (QUARANTINE) -> Print label -> QC inspection
-> APPROVED, or REJECTED with automatic NCR -> Create order -> Scan and reserve -> Dispatch -> Delivered

## 5. Alerts
Checked every 30 seconds while the app is open: out of stock, low stock, expired or expiring in
30 days, dispatch overdue or due in 3 days, pending QC, open NCR. Shown on screen, with optional
desktop notifications. There is no email or SMS, and nothing is sent when the app is closed.

## Automatic checks (added in version 2)
* Every 60 seconds while `python app.py` is running: stock, expiry and dispatch checks.
  New warnings are saved in the Audit log, even with no browser open. After a restart,
  warnings that are still active are logged again.
* Expired lots with stock are automatically REJECTED, get an NCR and are removed from pending orders.
  This cannot be undone in the app, so enter expiry dates carefully. Expiry applies after the date.
* Quality page: save a minimum and maximum for one test per component. The software then
  decides PASS/FAIL for that test from the reading you type. Visual, dimension and document
  checks remain manual. Readings are not collected from instruments.
* Restock quantities are suggestions only. No purchase orders are placed.

## 6. Tests
    python -m unittest discover tests -v

## 7. Demo script for your presentation (5 minutes)
1. Log in and show the dashboard alerts.
2. Receive a new batch and print its label.
3. Try to dispatch it before QC: the system blocks it.
4. Scan it on the Quality page and fail it: an NCR appears.
5. Receive another batch, pass it, scan it into an order and dispatch.
6. Show the stock reduction, alerts and audit log.

## 8. Entrepreneurship outline (assumptions to validate, not market research)
* Problem: small satellite teams using spreadsheets can lose traceability, use unchecked parts
  or miss shortages and delivery dates.
* Target users: college CubeSat labs, space-tech startups, small electronics suppliers.
* Solution: scan-based traceability with a QC gate before parts can be used.
* Possible revenue: free for student labs; monthly subscription for companies; paid setup and training.
* Costs to estimate: hosting, label printer, scanner, support, development time.
* Competitors to research: spreadsheets, general inventory tools, ERP/MES products.
* Validation: interview 10 potential users; run one pilot; measure picking errors and
  stock-check time before and after.
* Roadmap: cloud hosting, backups, email alerts, serial-level tracking, certificate uploads,
  supplier scorecards.

## 9. Limitations
This is a college prototype. It is not certified to any aerospace quality standard (such as
AS9100 or ECSS) and must not be used for flight hardware without further work and review.
