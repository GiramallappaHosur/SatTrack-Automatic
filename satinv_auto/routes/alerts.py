"""Stock, dispatch and quality alerts, calculated live from the database."""
from datetime import date, timedelta

from flask import Blueprint, jsonify

from database import one, rows
from helpers import login_required

bp = Blueprint("alerts", __name__, url_prefix="/api")

EXPIRY_WARNING_DAYS = 30
DISPATCH_WARNING_DAYS = 3


def build_alerts():
    alerts = []

    def add(key, level, kind, message):
        alerts.append({"key": key, "level": level, "type": kind, "message": message})

    today = date.today()

    # 1. STOCK alerts (only approved, unexpired, unreserved stock counts)
    for c in rows("""
        SELECT c.id, c.part_number, c.min_stock,
          COALESCE((SELECT SUM(quantity) FROM lots WHERE component_id=c.id
            AND status='APPROVED' AND (expiry_date IS NULL OR expiry_date>=?)),0)
          - COALESCE((SELECT SUM(i.quantity) FROM dispatch_items i
            JOIN dispatches d ON d.id=i.dispatch_id JOIN lots l ON l.id=i.lot_id
            WHERE l.component_id=c.id AND d.status='PENDING' AND l.status='APPROVED'
            AND (l.expiry_date IS NULL OR l.expiry_date>=?)),0) AS free
        FROM components c""", (today.isoformat(), today.isoformat())):
        if c["free"] <= 0:
            add(f"out-{c['id']}", "critical", "STOCK",
                f"{c['part_number']} is OUT OF STOCK (minimum {c['min_stock']}). "
                f"Suggested restock: at least {max(c['min_stock'] - c['free'], 1)}")
        elif c["free"] < c["min_stock"]:
            add(f"low-{c['id']}", "warning", "STOCK",
                f"{c['part_number']} is low: {c['free']} free, minimum {c['min_stock']}. "
                f"Suggested restock: at least {c['min_stock'] - c['free']}")

    # 2. EXPIRY alerts
    limit = (today + timedelta(days=EXPIRY_WARNING_DAYS)).isoformat()
    for lot in rows("SELECT code, expiry_date FROM lots WHERE quantity>0 "
                    "AND status!='REJECTED' AND expiry_date<=?", (limit,)):
        expired = lot["expiry_date"] < today.isoformat()
        add(f"exp-{lot['code']}-{expired}", "critical" if expired else "warning", "EXPIRY",
            f"{lot['code']} {'expired on' if expired else 'expires on'} {lot['expiry_date']}")

    # 3. DISPATCH alerts
    for o in rows("SELECT * FROM dispatches WHERE status='PENDING'"):
        days = (date.fromisoformat(o["due_date"]) - today).days
        label = f"DSP-{o['id']} ({o['customer']})"
        if days < 0:
            add(f"late-{o['id']}", "critical", "DISPATCH", f"{label} is OVERDUE by {-days} day(s)")
        elif days <= DISPATCH_WARNING_DAYS:
            add(f"due-{o['id']}", "warning", "DISPATCH",
                f"{label} is due {'today' if days == 0 else f'in {days} day(s)'}")

    # 4. QUALITY alerts
    for lot in rows("SELECT code FROM lots WHERE status='QUARANTINE'"):
        add(f"qc-{lot['code']}", "info", "QUALITY", f"{lot['code']} is waiting for QC inspection")
    for n in rows("SELECT id FROM ncrs WHERE status='OPEN'"):
        add(f"ncr-{n['id']}", "warning", "QUALITY", f"NCR #{n['id']} is still open")

    order = {"critical": 0, "warning": 1, "info": 2}
    return sorted(alerts, key=lambda a: order[a["level"]])


@bp.get("/alerts")
@login_required()
def alerts():
    return jsonify(build_alerts())


@bp.get("/dashboard")
@login_required()
def dashboard():
    count = lambda sql: one(sql)["n"]
    return jsonify(
        components=count("SELECT COUNT(*) n FROM components"),
        units=count("SELECT COALESCE(SUM(quantity),0) n FROM lots WHERE status!='REJECTED'"),
        pending_qc=count("SELECT COUNT(*) n FROM lots WHERE status='QUARANTINE'"),
        pending_dispatch=count("SELECT COUNT(*) n FROM dispatches WHERE status='PENDING'"),
        open_ncr=count("SELECT COUNT(*) n FROM ncrs WHERE status='OPEN'"),
        pass_rate=one("SELECT ROUND(100.0*SUM(result='PASS')/COUNT(*),1) n FROM inspections")["n"],
        alerts=build_alerts(),
    )
