"""Permission-based access control for shared workspaces.

Every workspace member has one role:

    viewer  - can read tasks and notes
    editor  - viewer + create, edit and delete tasks and notes
    owner   - editor + invite members, change roles, rename or delete the workspace

Roles are ranked, so "at least editor" is a simple number comparison.
Checks happen on the SERVER for every request. Hiding a button in the
page is only for convenience; it is never the protection.
"""

import functools

from flask import abort, g

from .db import get_db

ROLE_RANK = {"viewer": 1, "editor": 2, "owner": 3}
ROLES = tuple(ROLE_RANK)  # ('viewer', 'editor', 'owner')


def get_role(user_id, workspace_id):
    """Return the user's role in the workspace, or None if not a member."""
    row = get_db().execute(
        "SELECT role FROM membership WHERE user_id = ? AND workspace_id = ?",
        (user_id, workspace_id),
    ).fetchone()
    return row["role"] if row else None


def has_role(role, minimum):
    """True if `role` is at least as strong as `minimum`."""
    return role is not None and ROLE_RANK[role] >= ROLE_RANK[minimum]


def require_role(minimum):
    """Decorator for views that take a workspace_id URL argument.

    Usage:
        @require_role("editor")
        def new_task(workspace_id): ...

    Non-members get 404 (so they can't even tell the workspace exists).
    Members whose role is too weak get 403 Forbidden.
    The role is saved on g.role so templates can show the right buttons.
    """
    def decorator(view):
        @functools.wraps(view)
        def wrapped(workspace_id, **kwargs):
            role = get_role(g.user["id"], workspace_id)
            if role is None:
                abort(404)
            if not has_role(role, minimum):
                abort(403)
            g.role = role
            return view(workspace_id=workspace_id, **kwargs)
        return wrapped
    return decorator
