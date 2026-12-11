"""Database connection, setup and demo data."""
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from flask import current_app, g
from werkzeug.security import generate_password_hash

BASE_DIR = Path(__file__).parent


def get_db():
    """Return one SQLite connection per web request."""
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"], timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()  # uncommitted changes are discarded


def rows(sql, params=()):
    return [dict(r) for r in get_db().execute(sql, params).fetchall()]


def one(sql, params=()):
    row = get_db().execute(sql, params).fetchone()
    return dict(row) if row else None


def log(username, action, details):
    get_db().execute(
        "INSERT INTO activity (username, action, details) VALUES (?,?,?)",
        (username, action, details),
    )


def init_db(path, demo=True):
    """Create tables. On first run, add demo users and sample data."""
    db = sqlite3.connect(path)
    db.executescript((BASE_DIR / "schema.sql").read_text(encoding="utf-8"))
    first_run = db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
    if first_run:
        for name, password, role in [
            ("admin", "admin123", "admin"),
            ("store", "store123", "store"),
            ("qc", "qc123456", "qc"),
            ("viewer", "viewer123", "viewer"),
        ]:
            db.execute(
                "INSERT INTO users (username,password_hash,role) VALUES (?,?,?)",
                (name, generate_password_hash(password), role),
            )
    if first_run and demo:
        _add_demo_data(db)
    db.commit()
    db.close()


def _add_demo_data(db):
    today = date.today()
    parts = [
        ("EPS-SOL-001", "Triple-junction solar cell", "Power", "Demo Solar Co", "Space", "pcs", 50),
        ("EPS-BAT-002", "Li-ion battery cell", "Power", "Demo Cells Ltd", "Space", "pcs", 20),
        ("ADCS-RW-003", "Reaction wheel", "Attitude Control", "Demo Motion", "Space", "pcs", 4),
        ("COM-ANT-004", "S-band patch antenna", "Communication", "Demo RF Labs", "Industrial", "pcs", 5),
        ("OBC-MCU-005", "Radiation-tolerant MCU", "On-board Computer", "Demo Chips", "Rad-Hard", "pcs", 10),
    ]
    db.executemany(
        "INSERT INTO components (part_number,name,subsystem,supplier,grade,unit,min_stock) "
        "VALUES (?,?,?,?,?,?,?)", parts)
    lots = [
        ("LOT-000001", 1, "SC-A1", 120, "Rack A1", None, "APPROVED"),
        ("LOT-000002", 2, "BT-B7", 12, "Dry cabinet B2", (today + timedelta(days=20)).isoformat(), "APPROVED"),
        ("LOT-000003", 3, "RW-C2", 6, "Cleanroom C1", None, "QUARANTINE"),
        ("LOT-000004", 4, "AN-D4", 8, "Rack D4", None, "APPROVED"),
    ]
    db.executemany(
        "INSERT INTO lots (code,component_id,batch_no,quantity,location,expiry_date,status) "
        "VALUES (?,?,?,?,?,?,?)", lots)
    db.execute(
        "INSERT INTO dispatches (customer,mission,due_date) VALUES (?,?,?)",
        ("College CubeSat Lab", "DemoSat-1", (today + timedelta(days=2)).isoformat()))
    db.execute("INSERT INTO dispatch_items (dispatch_id,lot_id,quantity) VALUES (1,1,10)")
