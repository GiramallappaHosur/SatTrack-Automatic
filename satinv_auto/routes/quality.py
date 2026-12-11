"""Quality control inspections and Non-Conformance Reports (NCR)."""
import math

from flask import Blueprint, g, jsonify

from database import get_db, log, one, rows
from helpers import ApiError, begin_write, body, integer, login_required, text
from routes.inventory import find_lot

bp = Blueprint("quality", __name__, url_prefix="/api")

CHECKS = ("visual_ok", "dimension_ok", "electrical_ok", "document_ok")


def number(data, key):
    try:
        value = float(str(data.get(key, "")).strip())
    except ValueError:
        raise ApiError(f"{key.replace('_', ' ')} must be a number")
    if not math.isfinite(value):
        raise ApiError(f"{key.replace('_', ' ')} must be a number")
    return value


@bp.get("/qc-limits")
@login_required()
def list_limits():
    return jsonify(rows(
        "SELECT q.*, c.part_number FROM qc_limits q "
        "JOIN components c ON c.id=q.component_id ORDER BY c.part_number"))


@bp.post("/qc-limits")
@login_required("qc")
def save_limit():
    d = body()
    component_id = integer(d, "component_id", 1)
    parameter, unit = text(d, "parameter", limit=60), text(d, "unit", limit=20)
    low, high = number(d, "min_value"), number(d, "max_value")
    if low > high:
        raise ApiError("Minimum cannot be greater than maximum")
    if not one("SELECT id FROM components WHERE id=?", (component_id,)):
        raise ApiError("Component not found", 404)
    get_db().execute("INSERT OR REPLACE INTO qc_limits VALUES (?,?,?,?,?)",
                     (component_id, parameter, unit, low, high))
    log(g.user["username"], "QC LIMIT",
        f"component {component_id}: {parameter} {low:g} to {high:g} {unit}")
    get_db().commit()
    return jsonify(ok=True)


@bp.post("/inspections")
@login_required("qc")
def inspect():
    d = body()
    code, remarks = text(d, "code"), text(d, "remarks", False, 500)
    results = [d.get(k) is True for k in CHECKS]
    begin_write()
    lot = find_lot(code)
    auto_note = ""
    limit = one("SELECT * FROM qc_limits WHERE component_id=?", (lot["component_id"],))
    if limit:
        # AUTOMATIC CHECK: the software decides the electrical/functional result
        value = number(d, "measured_value")
        in_range = limit["min_value"] <= value <= limit["max_value"]
        results[CHECKS.index("electrical_ok")] = in_range
        auto_note = (f"Auto {'PASS' if in_range else 'FAIL'}: {limit['parameter']} = "
                     f"{value:g} {limit['unit']} (limits {limit['min_value']:g} "
                     f"to {limit['max_value']:g})")
    passed = all(results)  # every check must pass
    manual_failed = not all(ok for k, ok in zip(CHECKS, results)
                            if not (limit and k == "electrical_ok"))
    if manual_failed and not remarks:
        raise ApiError("Remarks are required when a manual check fails")
    remarks = " | ".join(x for x in (auto_note, remarks) if x)
    if lot["status"] == "REJECTED":
        raise ApiError("Rejected lots cannot be re-inspected. Receive replacements as a new lot.")
    if not passed and lot["reserved"]:
        # Remove failed stock from orders that have not shipped yet
        get_db().execute(
            "DELETE FROM dispatch_items WHERE lot_id=? AND dispatch_id IN "
            "(SELECT id FROM dispatches WHERE status='PENDING')", (lot["id"],))
        log(g.user["username"], "RESERVATION REMOVED", f"{lot['code']} failed QC")
    if passed and one("SELECT 1 AS x WHERE ? < date('now','localtime')", (lot["expiry_date"],)):
        raise ApiError("This lot has expired and cannot pass QC")
    result = "PASS" if passed else "FAIL"
    get_db().execute(
        "INSERT INTO inspections (lot_id,visual_ok,dimension_ok,electrical_ok,"
        "document_ok,result,remarks,inspector) VALUES (?,?,?,?,?,?,?,?)",
        (lot["id"], *results, result, remarks, g.user["username"]))
    get_db().execute("UPDATE lots SET status=? WHERE id=?",
                     ("APPROVED" if passed else "REJECTED", lot["id"]))
    if not passed:
        get_db().execute("INSERT INTO ncrs (lot_id,description) VALUES (?,?)",
                         (lot["id"], remarks))
    log(g.user["username"], "QC " + result, lot["code"])
    get_db().commit()
    return jsonify(result=result), 201


@bp.get("/inspections")
@login_required()
def list_inspections():
    return jsonify(rows(
        "SELECT i.*, l.code FROM inspections i JOIN lots l ON l.id=i.lot_id ORDER BY i.id DESC"))


@bp.get("/ncrs")
@login_required()
def list_ncrs():
    return jsonify(rows(
        "SELECT n.*, l.code FROM ncrs n JOIN lots l ON l.id=n.lot_id ORDER BY n.id DESC"))


@bp.post("/ncrs/<int:ncr_id>/close")
@login_required("qc")
def close_ncr(ncr_id):
    action = text(body(), "corrective_action", limit=500)
    cur = get_db().execute(
        "UPDATE ncrs SET status='CLOSED', corrective_action=? WHERE id=? AND status='OPEN'",
        (action, ncr_id))
    if cur.rowcount == 0:
        raise ApiError("Open NCR not found", 404)
    log(g.user["username"], "NCR CLOSED", f"NCR #{ncr_id}")
    get_db().commit()
    return jsonify(ok=True)
