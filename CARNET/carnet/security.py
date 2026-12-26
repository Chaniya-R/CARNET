"""CSRF protection.

A CSRF (cross-site request forgery) attack tricks a logged-in user's
browser into submitting a form to our site from another site. To block
it, every form includes a secret random token stored in the user's
session. A POST request without the matching token is rejected.
"""

import secrets

from flask import abort, request, session


def get_csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return session["csrf_token"]


def check_csrf():
    if request.method == "POST":
        sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
        # compare_digest takes the same time whether or not the strings match,
        # so an attacker can't guess the token one character at a time.
        if not sent or not secrets.compare_digest(sent, session.get("csrf_token", "")):
            abort(400, "Missing or invalid CSRF token.")


def init_app(app):
    app.before_request(check_csrf)
    # Makes {{ csrf_token() }} available in every template.
    app.jinja_env.globals["csrf_token"] = get_csrf_token
