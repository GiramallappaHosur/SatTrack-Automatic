"""Dispatch orders: create -> scan items -> dispatch -> deliver."""
from datetime import date

from flask import Blueprint, g, jsonify

from database import get_db, log, one, rows
from helpers import (ApiError, begin_write, body, integer, iso_date,
                     login_required, text)
from routes.inventory import find_lot

bp = Blueprint("dispatch", __name__, url_prefix="/api/dispatches")


def get_order(order_id, status):
    order = one("SELECT * FROM dispatches WHERE id=?", (order_id,))
    if not order:
        raise ApiError("Order not found", 404)
    if order["status"] != status:
        raise ApiError(f"Order must be {status}. It is {order['status']}.")
    return order


def order_items(order_id):
    return rows("""
        SELECT i.id, i.quantity, l.code, l.status AS lot_status, l.expiry_date,
               l.quantity AS in_stock, c.part_number, c.name
        FROM dispatch_items i JOIN lots l ON l.id=i.lot_id
        JOIN components c ON c.id=l.component_id
        WHERE i.dispatch_id=?""", (order_id,))


def check_usable(status, expiry):
    if status != "APPROVED":
        raise ApiError("Lot is not QC approved")
    if expiry and expiry < date.today().isoformat():
        raise ApiError("Lot has expired")


@bp.get("")
@login_required()
def list_orders():
    orders = rows("SELECT * FROM dispatches ORDER BY id DESC")
    for order in orders:
        order["items"] = order_items(order["id"])
    return jsonify(orders)


@bp.post("")
@login_required("store")
def create_order():
    d = body()
    customer, mission = text(d, "customer"), text(d, "mission", False)
    due = iso_date(d, "due_date")
    cur = get_db().execute(
        "INSERT INTO dispatches (customer,mission,due_date) VALUES (?,?,?)",
        (customer, mission, due))
    log(g.user["username"], "ORDER CREATED", f"DSP-{cur.lastrowid} for {customer}")
    get_db().commit()
    return jsonify(id=cur.lastrowid), 201


@bp.post("/<int:order_id>/items")
@login_required("store")
def add_item(order_id):
    """Reserve stock for an order (the lot code is usually scanned)."""
    d = body()
    code, qty = text(d, "code"), integer(d, "quantity", 1)
    begin_write()
    get_order(order_id, "PENDING")
    lot = find_lot(code)
    check_usable(lot["status"], lot["expiry_date"])
    free = lot["quantity"] - lot["reserved"]
    if qty > free:
        raise ApiError(f"Only {free} unreserved units are available")
    get_db().execute(
        "INSERT INTO dispatch_items (dispatch_id,lot_id,quantity) VALUES (?,?,?) "
        "ON CONFLICT(dispatch_id,lot_id) DO UPDATE SET quantity=quantity+excluded.quantity",
        (order_id, lot["id"], qty))
    log(g.user["username"], "RESERVED", f"{lot['code']}: {qty} for DSP-{order_id}")
    get_db().commit()
    return jsonify(ok=True), 201


@bp.post("/<int:order_id>/ship")
@login_required("store")
def ship(order_id):
    begin_write()
    get_order(order_id, "PENDING")
    items = order_items(order_id)
    if not items:
        raise ApiError("Add at least one item before dispatch")
    for item in items:  # re-check everything at the moment of shipping
        check_usable(item["lot_status"], item["expiry_date"])
        if item["quantity"] > item["in_stock"]:
            raise ApiError(f"Not enough stock in {item['code']}")
        get_db().execute("UPDATE lots SET quantity=quantity-? WHERE code=?",
                         (item["quantity"], item["code"]))
    get_db().execute(
        "UPDATE dispatches SET status='DISPATCHED', "
        "dispatched_at=datetime('now','localtime') WHERE id=?", (order_id,))
    log(g.user["username"], "DISPATCHED", f"DSP-{order_id}")
    get_db().commit()
    return jsonify(ok=True)


@bp.post("/<int:order_id>/deliver")
@login_required("store")
def deliver(order_id):
    begin_write()
    get_order(order_id, "DISPATCHED")
    get_db().execute("UPDATE dispatches SET status='DELIVERED' WHERE id=?", (order_id,))
    log(g.user["username"], "DELIVERED", f"DSP-{order_id}")
    get_db().commit()
    return jsonify(ok=True)


@bp.post("/<int:order_id>/cancel")
@login_required("store")
def cancel(order_id):
    begin_write()
    get_order(order_id, "PENDING")  # reservations are released automatically
    get_db().execute("UPDATE dispatches SET status='CANCELLED' WHERE id=?", (order_id,))
    log(g.user["username"], "CANCELLED", f"DSP-{order_id}")
    get_db().commit()
    return jsonify(ok=True)
