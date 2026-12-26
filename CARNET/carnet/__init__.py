"""CARNET: a productivity platform for students.

Uses the "application factory" pattern: create_app() builds and returns
a configured Flask app. Tests call it with their own config.
"""

import os

from flask import Flask, redirect, render_template, url_for


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-change-me"),
        DATABASE=os.path.join(app.instance_path, "carnet.sqlite"),
    )
    if test_config is not None:
        app.config.update(test_config)

    os.makedirs(app.instance_path, exist_ok=True)

    from . import db
    db.init_app(app)

    from . import security
    security.init_app(app)

    from . import auth, workspaces, tasks, notes
    app.register_blueprint(auth.bp)
    app.register_blueprint(workspaces.bp)
    app.register_blueprint(tasks.bp)
    app.register_blueprint(notes.bp)

    @app.route("/")
    def index():
        return redirect(url_for("workspaces.index"))

    messages = {
        400: "That request wasn't valid. Try reloading the page.",
        403: "Your role in this workspace doesn't allow that.",
        404: "That page doesn't exist, or you don't have access to it.",
    }
    for code, message in messages.items():
        app.register_error_handler(
            code,
            lambda e, code=code, message=message: (
                render_template("error.html", code=code, message=message), code
            ),
        )

    # Create the database automatically the first time the app runs.
    with app.app_context():
        if not os.path.exists(app.config["DATABASE"]):
            db.init_db()

    return app
