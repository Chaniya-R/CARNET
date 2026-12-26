"""Workspaces and sharing.

A workspace holds tasks and notes. Each user has one private "Personal"
workspace and can create shared ones and invite classmates by username.
"""

from flask import (
    Blueprint, abort, flash, g, redirect, render_template, request, url_for,
)

from .auth import login_required
from .db import get_db
from .permissions import ROLES, has_role, require_role

bp = Blueprint("workspaces", __name__, url_prefix="/workspaces")


def get_workspace(workspace_id):
    ws = get_db().execute(
        "SELECT * FROM workspace WHERE id = ?", (workspace_id,)
    ).fetchone()
    if ws is None:
        abort(404)
    return ws


def count_owners(workspace_id):
    return get_db().execute(
        "SELECT COUNT(*) FROM membership WHERE workspace_id = ? AND role = 'owner'",
        (workspace_id,),
    ).fetchone()[0]


@bp.route("/")
@login_required
def index():
    workspaces = get_db().execute(
        """
        SELECT w.id, w.name, w.is_personal, m.role,
               (SELECT COUNT(*) FROM task t WHERE t.workspace_id = w.id AND t.done = 0) AS open_tasks,
               (SELECT COUNT(*) FROM note n WHERE n.workspace_id = w.id) AS notes,
               (SELECT COUNT(*) FROM membership m2 WHERE m2.workspace_id = w.id) AS members
        FROM workspace w
        JOIN membership m ON m.workspace_id = w.id
        WHERE m.user_id = ?
        ORDER BY w.is_personal DESC, w.name COLLATE NOCASE
        """,
        (g.user["id"],),
    ).fetchall()
    return render_template("workspaces/index.html", workspaces=workspaces)


@bp.route("/new", methods=("POST",))
@login_required
def create():
    name = request.form.get("name", "").strip()
    if not name or len(name) > 60:
        flash("Workspace name must be 1-60 characters.")
        return redirect(url_for("workspaces.index"))

    db = get_db()
    cur = db.execute("INSERT INTO workspace (name) VALUES (?)", (name,))
    db.execute(
        "INSERT INTO membership (user_id, workspace_id, role) VALUES (?, ?, 'owner')",
        (g.user["id"], cur.lastrowid),
    )
    db.commit()
    return redirect(url_for("workspaces.view", workspace_id=cur.lastrowid))


@bp.route("/<int:workspace_id>")
@login_required
@require_role("viewer")
def view(workspace_id):
    ws = get_workspace(workspace_id)
    db = get_db()
    show = request.args.get("show", "open")  # open | done | all
    course = request.args.get("course", "")

    query = "SELECT * FROM task WHERE workspace_id = ?"
    params = [workspace_id]
    if show == "open":
        query += " AND done = 0"
    elif show == "done":
        query += " AND done = 1"
    if course:
        query += " AND course = ?"
        params.append(course)
    # Tasks with no due date go last; otherwise soonest first.
    query += " ORDER BY done, due_date IS NULL, due_date, created_at"
    tasks = db.execute(query, params).fetchall()

    courses = [r["course"] for r in db.execute(
        "SELECT DISTINCT course FROM task WHERE workspace_id = ? AND course != '' ORDER BY course",
        (workspace_id,),
    )]
    notes = db.execute(
        "SELECT n.*, u.username FROM note n JOIN user u ON u.id = n.created_by "
        "WHERE n.workspace_id = ? ORDER BY n.updated_at DESC",
        (workspace_id,),
    ).fetchall()
    return render_template(
        "workspaces/view.html", ws=ws, tasks=tasks, notes=notes,
        courses=courses, show=show, course=course,
        can_edit=has_role(g.role, "editor"), is_owner=has_role(g.role, "owner"),
    )


@bp.route("/<int:workspace_id>/rename", methods=("POST",))
@login_required
@require_role("owner")
def rename(workspace_id):
    name = request.form.get("name", "").strip()
    if not name or len(name) > 60:
        flash("Workspace name must be 1-60 characters.")
    else:
        db = get_db()
        db.execute("UPDATE workspace SET name = ? WHERE id = ?", (name, workspace_id))
        db.commit()
    return redirect(url_for("workspaces.members", workspace_id=workspace_id))


@bp.route("/<int:workspace_id>/delete", methods=("POST",))
@login_required
@require_role("owner")
def delete(workspace_id):
    ws = get_workspace(workspace_id)
    if ws["is_personal"]:
        flash("Your personal workspace can't be deleted.")
        return redirect(url_for("workspaces.view", workspace_id=workspace_id))
    db = get_db()
    db.execute("DELETE FROM workspace WHERE id = ?", (workspace_id,))  # cascades to tasks, notes, members
    db.commit()
    flash(f"Deleted workspace {ws['name']}.")
    return redirect(url_for("workspaces.index"))


# ---------- Members and sharing ----------

@bp.route("/<int:workspace_id>/members")
@login_required
@require_role("viewer")
def members(workspace_id):
    ws = get_workspace(workspace_id)
    rows = get_db().execute(
        "SELECT u.id, u.username, m.role FROM membership m JOIN user u ON u.id = m.user_id "
        "WHERE m.workspace_id = ? "
        "ORDER BY CASE m.role WHEN 'owner' THEN 0 WHEN 'editor' THEN 1 ELSE 2 END, u.username",
        (workspace_id,),
    ).fetchall()
    return render_template(
        "workspaces/members.html", ws=ws, members=rows, roles=ROLES,
        is_owner=has_role(g.role, "owner"),
    )


@bp.route("/<int:workspace_id>/members/add", methods=("POST",))
@login_required
@require_role("owner")
def add_member(workspace_id):
    ws = get_workspace(workspace_id)
    if ws["is_personal"]:
        flash("Personal workspaces can't be shared. Create a shared workspace instead.")
        return redirect(url_for("workspaces.members", workspace_id=workspace_id))

    username = request.form.get("username", "").strip()
    role = request.form.get("role", "viewer")
    if role not in ROLES:
        abort(400)

    db = get_db()
    user = db.execute("SELECT id FROM user WHERE username = ?", (username,)).fetchone()
    if user is None:
        flash(f"No user named {username}.")
    elif db.execute(
        "SELECT 1 FROM membership WHERE user_id = ? AND workspace_id = ?",
        (user["id"], workspace_id),
    ).fetchone():
        flash(f"{username} is already a member.")
    else:
        db.execute(
            "INSERT INTO membership (user_id, workspace_id, role) VALUES (?, ?, ?)",
            (user["id"], workspace_id, role),
        )
        db.commit()
        flash(f"Added {username} as {role}.")
    return redirect(url_for("workspaces.members", workspace_id=workspace_id))


@bp.route("/<int:workspace_id>/members/<int:user_id>/role", methods=("POST",))
@login_required
@require_role("owner")
def change_role(workspace_id, user_id):
    role = request.form.get("role")
    if role not in ROLES:
        abort(400)
    db = get_db()
    current = db.execute(
        "SELECT role FROM membership WHERE user_id = ? AND workspace_id = ?",
        (user_id, workspace_id),
    ).fetchone()
    if current is None:
        abort(404)
    # A workspace must always keep at least one owner.
    if current["role"] == "owner" and role != "owner" and count_owners(workspace_id) == 1:
        flash("A workspace needs at least one owner.")
    else:
        db.execute(
            "UPDATE membership SET role = ? WHERE user_id = ? AND workspace_id = ?",
            (role, user_id, workspace_id),
        )
        db.commit()
    return redirect(url_for("workspaces.members", workspace_id=workspace_id))


@bp.route("/<int:workspace_id>/members/<int:user_id>/remove", methods=("POST",))
@login_required
@require_role("viewer")
def remove_member(workspace_id, user_id):
    # Owners can remove anyone; anyone else can only remove themselves (leave).
    if user_id != g.user["id"] and not has_role(g.role, "owner"):
        abort(403)
    db = get_db()
    target = db.execute(
        "SELECT role FROM membership WHERE user_id = ? AND workspace_id = ?",
        (user_id, workspace_id),
    ).fetchone()
    if target is None:
        abort(404)
    if target["role"] == "owner" and count_owners(workspace_id) == 1:
        flash("The last owner can't leave. Make someone else an owner first, or delete the workspace.")
        return redirect(url_for("workspaces.members", workspace_id=workspace_id))

    db.execute(
        "DELETE FROM membership WHERE user_id = ? AND workspace_id = ?",
        (user_id, workspace_id),
    )
    db.commit()
    if user_id == g.user["id"]:
        flash("You left the workspace.")
        return redirect(url_for("workspaces.index"))
    return redirect(url_for("workspaces.members", workspace_id=workspace_id))
