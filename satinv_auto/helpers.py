"""Login checks and input validation shared by all API routes."""
from datetime import date
from functools import wraps

from flask import g, jsonify, request, session

from database import get_db, one


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message, self.status = message, status


def login_required(*roles):
    """Allow only logged-in users. Admin is always allowed."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user = one("SELECT id, username, role FROM users WHERE id=?",
                       (session.get("user_id"),))
            if not user:
                return jsonify(error="Please log in"), 401
            if roles and user["role"] not in roles and user["role"] != "admin":
                return jsonify(error="Your role cannot do this action"), 403
            g.user = user
            return view(*args, **kwargs)
        return wrapper
    return decorator


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("JSON data is required")
    return data


def text(data, key, required=True, limit=200):
    value = str(data.get(key) or "").strip()
    if required and not value:
        raise ApiError(f"{key.replace('_', ' ')} is required")
    if len(value) > limit:
        raise ApiError(f"{key.replace('_', ' ')} is too long")
    return value


def integer(data, key, minimum=0):
    raw = str(data.get(key, "")).strip()
    if not raw.isdecimal() or len(raw) > 9 or int(raw) < minimum:
        raise ApiError(f"{key.replace('_', ' ')} must be a whole number, at least {minimum}")
    return int(raw)


def iso_date(data, key, required=True):
    value = text(data, key, required)
    if not value:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise ApiError(f"{key.replace('_', ' ')} must be a date (YYYY-MM-DD)")


def begin_write():
    """Lock the database so two users cannot change the same stock at once."""
    get_db().execute("BEGIN IMMEDIATE")
