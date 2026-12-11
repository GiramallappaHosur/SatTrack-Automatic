"""Login, logout, password change and user management."""
import sqlite3

from flask import Blueprint, g, jsonify, session
from werkzeug.security import check_password_hash, generate_password_hash

from database import get_db, log, one, rows
from helpers import ApiError, body, login_required, text

bp = Blueprint("auth", __name__, url_prefix="/api")


@bp.post("/login")
def login():
    data = body()
    user = one("SELECT * FROM users WHERE username=?", (text(data, "username"),))
    if not user or not check_password_hash(user["password_hash"], text(data, "password")):
        raise ApiError("Wrong username or password", 401)
    session.clear()
    session["user_id"] = user["id"]
    return jsonify(username=user["username"], role=user["role"])


@bp.post("/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@bp.get("/me")
@login_required()
def me():
    return jsonify(g.user)


@bp.post("/password")
@login_required()
def change_password():
    data = body()
    old, new = text(data, "old_password"), text(data, "new_password")
    user = one("SELECT * FROM users WHERE id=?", (g.user["id"],))
    if not check_password_hash(user["password_hash"], old):
        raise ApiError("Old password is wrong")
    if len(new) < 8:
        raise ApiError("New password needs at least 8 characters")
    get_db().execute("UPDATE users SET password_hash=? WHERE id=?",
                     (generate_password_hash(new), g.user["id"]))
    get_db().commit()
    return jsonify(ok=True)


@bp.get("/users")
@login_required("admin")
def list_users():
    return jsonify(rows("SELECT id, username, role FROM users ORDER BY id"))


@bp.post("/users")
@login_required("admin")
def add_user():
    data = body()
    name, password, role = text(data, "username"), text(data, "password"), text(data, "role")
    if role not in ("admin", "store", "qc", "viewer"):
        raise ApiError("Invalid role")
    if len(password) < 8:
        raise ApiError("Password needs at least 8 characters")
    try:
        get_db().execute("INSERT INTO users (username,password_hash,role) VALUES (?,?,?)",
                         (name, generate_password_hash(password), role))
    except sqlite3.IntegrityError:
        raise ApiError("Username already exists", 409)
    log(g.user["username"], "ADD USER", f"{name} ({role})")
    get_db().commit()
    return jsonify(ok=True), 201
