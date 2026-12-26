"""Sign up, log in, log out.

Passwords are never stored directly. We store a salted hash made by
Werkzeug (scrypt by default), and check a login by hashing the
attempt and comparing.
"""

import functools
import sqlite3

from flask import (
    Blueprint, flash, g, redirect, render_template, request, session, url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db

bp = Blueprint("auth", __name__, url_prefix="/auth")


def login_required(view):
    """Decorator: send anonymous visitors to the login page."""
    @functools.wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            return redirect(url_for("auth.login"))
        return view(**kwargs)
    return wrapped_view


@bp.before_app_request
def load_logged_in_user():
    """Runs before every request: put the current user (or None) on g.user."""
    user_id = session.get("user_id")
    g.user = None
    if user_id is not None:
        g.user = get_db().execute(
            "SELECT id, username FROM user WHERE id = ?", (user_id,)
        ).fetchone()


def validate_signup(username, password):
    """Return an error message, or None if the input is fine."""
    if not username:
        return "Username is required."
    if len(username) > 30 or not username.replace("_", "").isalnum():
        return "Username must be 1-30 letters, numbers or underscores."
    if len(password) < 8:
        return "Password must be at least 8 characters."
    return None


@bp.route("/register", methods=("GET", "POST"))
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        error = validate_signup(username, password)

        if error is None:
            db = get_db()
            try:
                cur = db.execute(
                    "INSERT INTO user (username, password_hash) VALUES (?, ?)",
                    (username, generate_password_hash(password)),
                )
                user_id = cur.lastrowid
                # Every new user gets a private workspace for personal notes and tasks.
                cur = db.execute(
                    "INSERT INTO workspace (name, is_personal) VALUES (?, 1)",
                    ("Personal",),
                )
                db.execute(
                    "INSERT INTO membership (user_id, workspace_id, role) VALUES (?, ?, 'owner')",
                    (user_id, cur.lastrowid),
                )
                db.commit()
            except sqlite3.IntegrityError:
                # The UNIQUE constraint on username failed.
                db.rollback()
                error = f"Username {username} is already taken."
            else:
                flash("Account created. Please log in.")
                return redirect(url_for("auth.login"))

        flash(error)

    return render_template("auth/register.html")


@bp.route("/login", methods=("GET", "POST"))
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = get_db().execute(
            "SELECT * FROM user WHERE username = ?", (username,)
        ).fetchone()

        # Same message either way, so attackers can't learn which usernames exist.
        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Incorrect username or password.")
        else:
            session.clear()  # prevents session fixation
            session["user_id"] = user["id"]
            return redirect(url_for("workspaces.index"))

    return render_template("auth/login.html")


@bp.route("/logout", methods=("POST",))
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
