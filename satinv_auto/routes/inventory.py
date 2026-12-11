"""Components, stock lots, scanning and stock movements."""
import sqlite3

from flask import Blueprint, g, jsonify

from database import get_db, log, one, rows
from helpers import (ApiError, begin_write, body, integer, iso_date,
                     login_required, text)

bp = Blueprint("inventory", __name__, url_prefix="/api")

LOT_SQL = """
SELECT l.*, c.part_number, c.name, c.unit, c.subsystem,
       COALESCE((SELECT SUM(i.quantity) FROM dispatch_items i
                 JOIN dispatches d ON d.id = i.dispatch_id
                 WHERE i.lot_id = l.id AND d.status = 'PENDING'), 0) AS reserved
FROM lots l JOIN components c ON c.id = l.component_id
"""


def find_lot(code):
    lot = one(LOT_SQL + " WHERE l.code = ?", (code.strip().upper(),))
    if not lot:
        raise ApiError(f"No lot found for code '{code}'", 404)
    return lot


@bp.get("/components")
@login_required()
def list_components():
    # "available" = approved, not expired stock
    return jsonify(rows("""
        SELECT c.*, COALESCE(SUM(CASE WHEN l.status='APPROVED'
               AND (l.expiry_date IS NULL OR l.expiry_date >= date('now','localtime'))
               THEN l.quantity ELSE 0 END), 0) AS available
        FROM components c LEFT JOIN lots l ON l.component_id = c.id
        GROUP BY c.id ORDER BY c.part_number"""))


@bp.post("/components")
@login_required("store")
def add_component():
    d = body()
    values = (text(d, "part_number").upper(), text(d, "name"), text(d, "subsystem"),
              text(d, "supplier", False), text(d, "grade"), text(d, "unit"),
              integer(d, "min_stock"))
    try:
        get_db().execute(
            "INSERT INTO components (part_number,name,subsystem,supplier,grade,unit,min_stock) "
            "VALUES (?,?,?,?,?,?,?)", values)
    except sqlite3.IntegrityError:
        raise ApiError("Part number already exists", 409)
    log(g.user["username"], "ADD COMPONENT", values[0])
    get_db().commit()
    return jsonify(ok=True), 201


@bp.get("/lots")
@login_required()
def list_lots():
    return jsonify(rows(LOT_SQL + " ORDER BY l.id DESC"))


@bp.get("/scan/<path:code>")
@login_required()
def scan(code):
    """Called whenever a QR code or barcode is scanned."""
    lot = find_lot(code)
    lot["inspections"] = rows(
        "SELECT * FROM inspections WHERE lot_id=? ORDER BY id DESC", (lot["id"],))
    return jsonify(lot)


@bp.post("/lots")
@login_required("store")
def receive_lot():
    """Stock IN. New stock always waits in QUARANTINE until QC passes it."""
    d = body()
    component_id = integer(d, "component_id", 1)
    batch, qty = text(d, "batch_no"), integer(d, "quantity", 1)
    location, expiry = text(d, "location"), iso_date(d, "expiry_date", False)
    begin_write()
    if not one("SELECT id FROM components WHERE id=?", (component_id,)):
        raise ApiError("Component not found", 404)
    cur = get_db().execute(
        "INSERT INTO lots (component_id,batch_no,quantity,location,expiry_date) "
        "VALUES (?,?,?,?,?)", (component_id, batch, qty, location, expiry))
    code = f"LOT-{cur.lastrowid:06d}"
    get_db().execute("UPDATE lots SET code=? WHERE id=?", (code, cur.lastrowid))
    log(g.user["username"], "STOCK IN", f"{code}: {qty} units")
    get_db().commit()
    return jsonify(code=code), 201


@bp.post("/lots/<code>/issue")
@login_required("store")
def issue_stock(code):
    """Stock OUT for internal use (assembly, testing)."""
    d = body()
    qty, reason = integer(d, "quantity", 1), text(d, "reason")
    begin_write()
    lot = find_lot(code)
    if lot["status"] != "APPROVED":
        raise ApiError("Only QC-approved stock can be issued")
    if one("SELECT 1 AS x WHERE ? < date('now','localtime')", (lot["expiry_date"],)):
        raise ApiError("This lot has expired")
    free = lot["quantity"] - lot["reserved"]
    if qty > free:
        raise ApiError(f"Only {free} unreserved units are available")
    get_db().execute("UPDATE lots SET quantity=quantity-? WHERE id=?", (qty, lot["id"]))
    log(g.user["username"], "STOCK OUT", f"{lot['code']}: {qty} units - {reason}")
    get_db().commit()
    return jsonify(ok=True)


@bp.get("/activity")
@login_required()
def activity():
    return jsonify(rows("SELECT * FROM activity ORDER BY id DESC LIMIT 200"))
