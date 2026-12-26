"""Academic tasks: create, edit, complete and delete."""

from datetime import date

from flask import (
    Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for, g,
)

from .auth import login_required
from .db import get_db
from .permissions import require_role

bp = Blueprint("tasks", __name__, url_prefix="/workspaces/<int:workspace_id>/tasks")


def get_task(workspace_id, task_id):
    """Fetch a task, making sure it belongs to this workspace.

    Without the workspace_id check, an editor of workspace A could edit
    task 7 of workspace B just by changing the number in the URL
    (an "insecure direct object reference" bug).
    """
    task = get_db().execute(
        "SELECT * FROM task WHERE id = ? AND workspace_id = ?", (task_id, workspace_id)
    ).fetchone()
    if task is None:
        abort(404)
    return task


def read_form():
    """Validate the task form. Returns (values, error)."""
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    course = request.form.get("course", "").strip().upper()
    due_date = request.form.get("due_date", "").strip() or None

    if not title:
        return None, "Title is required."
    if len(title) > 120:
        return None, "Title must be 120 characters or less."
    if due_date:
        try:
            date.fromisoformat(due_date)
        except ValueError:
            return None, "Due date must look like 2027-01-15."
    return {"title": title, "description": description, "course": course, "due_date": due_date}, None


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
            db.execute(
                "INSERT INTO task (workspace_id, created_by, title, description, course, due_date) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (workspace_id, g.user["id"], values["title"], values["description"],
                 values["course"], values["due_date"]),
            )
            db.commit()
            return redirect(url_for("workspaces.view", workspace_id=workspace_id))
    return render_template("workspaces/task_form.html", workspace_id=workspace_id, task=None)


@bp.route("/<int:task_id>/edit", methods=("GET", "POST"))
@login_required
@require_role("editor")
def edit(workspace_id, task_id):
    task = get_task(workspace_id, task_id)
    if request.method == "POST":
        values, error = read_form()
        if error:
            flash(error)
        else:
            db = get_db()
            db.execute(
                "UPDATE task SET title = ?, description = ?, course = ?, due_date = ? WHERE id = ?",
                (values["title"], values["description"], values["course"],
                 values["due_date"], task_id),
            )
            db.commit()
            return redirect(url_for("workspaces.view", workspace_id=workspace_id))
    return render_template("workspaces/task_form.html", workspace_id=workspace_id, task=task)


@bp.route("/<int:task_id>/toggle", methods=("POST",))
@login_required
@require_role("editor")
def toggle(workspace_id, task_id):
    """Mark a task done or not done. Called by JavaScript (fetch) or a plain form."""
    task = get_task(workspace_id, task_id)
    new_value = 0 if task["done"] else 1
    db = get_db()
    db.execute("UPDATE task SET done = ? WHERE id = ?", (new_value, task_id))
    db.commit()
    if request.headers.get("X-Requested-With") == "fetch":
        return jsonify({"id": task_id, "done": bool(new_value)})
    return redirect(url_for("workspaces.view", workspace_id=workspace_id))


@bp.route("/<int:task_id>/delete", methods=("POST",))
@login_required
@require_role("editor")
def delete(workspace_id, task_id):
    get_task(workspace_id, task_id)
    db = get_db()
    db.execute("DELETE FROM task WHERE id = ?", (task_id,))
    db.commit()
    return redirect(url_for("workspaces.view", workspace_id=workspace_id))
