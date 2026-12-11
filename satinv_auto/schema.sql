-- Database design for SatTrack (SQLite)
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('admin','store','qc','viewer'))
);

-- Master list: WHAT parts exist
CREATE TABLE IF NOT EXISTS components (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    part_number TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    subsystem   TEXT NOT NULL,
    supplier    TEXT NOT NULL DEFAULT '',
    grade       TEXT NOT NULL DEFAULT 'Commercial',
    unit        TEXT NOT NULL DEFAULT 'pcs',
    min_stock   INTEGER NOT NULL DEFAULT 0 CHECK (min_stock >= 0)
);

-- Physical stock: every received batch gets one scannable code
CREATE TABLE IF NOT EXISTS lots (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    code         TEXT UNIQUE,
    component_id INTEGER NOT NULL REFERENCES components(id),
    batch_no     TEXT NOT NULL,
    quantity     INTEGER NOT NULL CHECK (quantity >= 0),
    location     TEXT NOT NULL,
    expiry_date  TEXT,
    status       TEXT NOT NULL DEFAULT 'QUARANTINE'
                 CHECK (status IN ('QUARANTINE','APPROVED','REJECTED')),
    received_at  TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS inspections (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    lot_id       INTEGER NOT NULL REFERENCES lots(id),
    visual_ok    INTEGER NOT NULL,
    dimension_ok INTEGER NOT NULL,
    electrical_ok INTEGER NOT NULL,
    document_ok  INTEGER NOT NULL,
    result       TEXT NOT NULL CHECK (result IN ('PASS','FAIL')),
    remarks      TEXT NOT NULL DEFAULT '',
    inspector    TEXT NOT NULL,
    created_at   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

-- Non-Conformance Report: raised automatically when QC fails
CREATE TABLE IF NOT EXISTS ncrs (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    lot_id            INTEGER NOT NULL REFERENCES lots(id),
    description       TEXT NOT NULL,
    status            TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','CLOSED')),
    corrective_action TEXT NOT NULL DEFAULT '',
    created_at        TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS dispatches (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    customer      TEXT NOT NULL,
    mission       TEXT NOT NULL DEFAULT '',
    due_date      TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'PENDING'
                  CHECK (status IN ('PENDING','DISPATCHED','DELIVERED','CANCELLED')),
    dispatched_at TEXT
);

CREATE TABLE IF NOT EXISTS dispatch_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    dispatch_id INTEGER NOT NULL REFERENCES dispatches(id),
    lot_id      INTEGER NOT NULL REFERENCES lots(id),
    quantity    INTEGER NOT NULL CHECK (quantity > 0),
    UNIQUE (dispatch_id, lot_id)
);

-- Audit trail: who did what, and when
CREATE TABLE IF NOT EXISTS activity (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    username   TEXT NOT NULL,
    action     TEXT NOT NULL,
    details    TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

-- Pass/fail limits used by the automatic quality check (one test per component)
CREATE TABLE IF NOT EXISTS qc_limits (
    component_id INTEGER PRIMARY KEY REFERENCES components(id),
    parameter    TEXT NOT NULL,
    unit         TEXT NOT NULL,
    min_value    REAL NOT NULL,
    max_value    REAL NOT NULL
);
