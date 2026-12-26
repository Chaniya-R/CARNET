"""Notes inside a workspace."""

from flask import (
    Blueprint, abort, flash, g, redirect, render_template, request, url_for,
)

from .auth import login_required
from .db import get_db
from .permissions import has_role, require_role

bp = Blueprint("notes", __name__, url_prefix="/workspaces/<int:workspace_id>/notes")


def get_note(workspace_id, note_id):
    note = get_db().execute(
        "SELECT n.*, u.username FROM note n JOIN user u ON u.id = n.created_by "
        "WHERE n.id = ? AND n.workspace_id = ?",
        (note_id, workspace_id),
    ).fetchone()
    if note is None:
        abort(404)
    return note


def read_form():
    title = request.form.get("title", "").strip()
    body = request.form.get("body", "")
    if not title:
        return None, "Title is required."
    if len(title) > 120:
        return None, "Title must be 120 characters or less."
    return {"title": title, "body": body}, None


@bp.route("/<int:note_id>")
@login_required
@require_role("viewer")
def view(workspace_id, note_id):
    note = get_note(workspace_id, note_id)
    return render_template(
        "workspaces/note_view.html", workspace_id=workspace_id, note=note,
        can_edit=has_role(g.role, "editor"),
    )


@bp.route("/new", methods=("GET", "POST"))
@login_required
@require_role("editor")
def create(workspace_id):
    if request.method == "POST":
        values, error = read_form()
        if error:
            flash(error)
        else:
            db = get_db()
            cur = db.execute(
                "INSERT INTO note (workspace_id, created_by, title, body) VALUES (?, ?, ?, ?)",
                (workspace_id, g.user["id"], values["title"], values["body"]),
            )
            db.commit()
            return redirect(url_for("notes.view", workspace_id=workspace_id, note_id=cur.lastrowid))
    return render_template("workspaces/note_form.html", workspace_id=workspace_id, note=None)


@bp.route("/<int:note_id>/edit", methods=("GET", "POST"))
@login_required
@require_role("editor")
def edit(workspace_id, note_id):
    note = get_note(workspace_id, note_id)
    if request.method == "POST":
        values, error = read_form()
        if error:
            flash(error)
        else:
            db = get_db()
            db.execute(
                "UPDATE note SET title = ?, body = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (values["title"], values["body"], note_id),
            )
            db.commit()
            return redirect(url_for("notes.view", workspace_id=workspace_id, note_id=note_id))
    return render_template("workspaces/note_form.html", workspace_id=workspace_id, note=note)


@bp.route("/<int:note_id>/delete", methods=("POST",))
@login_required
@require_role("editor")
def delete(workspace_id, note_id):
    get_note(workspace_id, note_id)
    db = get_db()
    db.execute("DELETE FROM note WHERE id = ?", (note_id,))
    db.commit()
    return redirect(url_for("workspaces.view", workspace_id=workspace_id))
