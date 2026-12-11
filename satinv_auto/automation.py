"""Automatic checks that run in the background while the server is running.

Every 60 seconds:
  * QUALITY: expired lots with stock are rejected, an NCR is raised and
    their reservations are removed from pending orders.
  * STOCK / DISPATCH: all alerts are recalculated, and NEW ones are written
    to the audit log (so they are recorded even if no browser is open).
"""
import threading
import traceback

from database import get_db, log, rows
from routes.alerts import build_alerts

CHECK_EVERY_SECONDS = 60
SYSTEM = "SYSTEM (auto)"


def reject_expired_lots():
    db = get_db()
    expired = rows(
        "SELECT id, code, expiry_date FROM lots WHERE quantity>0 AND status!='REJECTED' "
        "AND expiry_date < date('now','localtime')")
    for lot in expired:
        reason = f"Automatic check: lot expired on {lot['expiry_date']}"
        db.execute("UPDATE lots SET status='REJECTED' WHERE id=?", (lot["id"],))
        db.execute("INSERT INTO ncrs (lot_id,description) VALUES (?,?)", (lot["id"], reason))
        db.execute(
            "DELETE FROM dispatch_items WHERE lot_id=? AND dispatch_id IN "
            "(SELECT id FROM dispatches WHERE status='PENDING')", (lot["id"],))
        log(SYSTEM, "AUTO REJECT", f"{lot['code']} expired; removed from pending orders")


def record_new_alerts(seen):
    """Log each alert once when it appears. Returns the alerts active now."""
    active = set()
    for alert in build_alerts():
        if alert["level"] == "info":
            continue
        active.add(alert["key"])
        if alert["key"] not in seen:
            log(SYSTEM, "ALERT " + alert["type"], alert["message"])
    return active


def run_checks(app, seen):
    """Run all checks once, as one database transaction."""
    with app.app_context():
        get_db().execute("BEGIN IMMEDIATE")
        reject_expired_lots()
        active = record_new_alerts(seen)
        get_db().commit()
    return active


def start_automation(app):
    stop = threading.Event()

    def loop():
        seen = set()
        while True:
            try:
                seen = run_checks(app, seen)
            except Exception:  # keep checking even if one round fails
                traceback.print_exc()
            if stop.wait(CHECK_EVERY_SECONDS):
                break

    threading.Thread(target=loop, daemon=True).start()
    print(f"Automatic checks are ON (every {CHECK_EVERY_SECONDS} seconds)")
    return stop
