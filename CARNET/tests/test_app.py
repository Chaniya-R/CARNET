from carnet.db import get_db
from carnet.permissions import has_role


def make_shared_workspace(owner, name="CS 136 group"):
    resp = owner.post("/workspaces/new", {"name": name})
    return int(resp.headers["Location"].rstrip("/").split("/")[-1])


# ---------- auth ----------

def test_register_and_login(make_client):
    c = make_client()
    assert c.register("alice").status_code == 302
    resp = c.login("alice")
    assert resp.headers["Location"].endswith("/workspaces/")
    assert b"Personal" in c.get("/workspaces/").data


def test_password_is_hashed(app, make_client):
    make_client().register("alice", "supersecret1")
    with app.app_context():
        row = get_db().execute("SELECT password_hash FROM user").fetchone()
    assert "supersecret1" not in row["password_hash"]


def test_duplicate_username_rejected(make_client):
    c = make_client()
    c.register("alice")
    resp = c.register("alice")
    assert b"already taken" in resp.data


def test_wrong_password(make_client):
    c = make_client()
    c.register("alice")
    assert b"Incorrect username or password" in c.login("alice", "wrongpass1").data


def test_login_required(make_client):
    resp = make_client().get("/workspaces/")
    assert "/auth/login" in resp.headers["Location"]


def test_post_without_csrf_token_rejected(make_client):
    c = make_client().signup_and_login("alice")
    resp = c.client.post("/workspaces/new", data={"name": "x"})
    assert resp.status_code == 400


# ---------- tasks and notes ----------

def test_task_crud(make_client):
    c = make_client().signup_and_login("alice")
    ws = make_shared_workspace(c)
    c.post(f"/workspaces/{ws}/tasks/new", {"title": "A2", "course": "cs 136", "due_date": "2027-01-20"})
    page = c.get(f"/workspaces/{ws}").data
    assert b"A2" in page and b"CS 136" in page

    c.post(f"/workspaces/{ws}/tasks/1/toggle")
    assert b"A2" not in c.get(f"/workspaces/{ws}?show=open").data
    assert b"A2" in c.get(f"/workspaces/{ws}?show=done").data

    c.post(f"/workspaces/{ws}/tasks/1/edit", {"title": "A2 final"})
    assert b"A2 final" in c.get(f"/workspaces/{ws}?show=all").data

    c.post(f"/workspaces/{ws}/tasks/1/delete")
    assert b"A2" not in c.get(f"/workspaces/{ws}?show=all").data


def test_bad_due_date(make_client):
    c = make_client().signup_and_login("alice")
    resp = c.post("/workspaces/1/tasks/new", {"title": "x", "due_date": "tomorrow"})
    assert b"Due date must look like" in resp.data


def test_note_crud(make_client):
    c = make_client().signup_and_login("alice")
    c.post("/workspaces/1/notes/new", {"title": "Lecture 3", "body": "Recursion <b>rocks</b>"})
    page = c.get("/workspaces/1/notes/1").data
    assert b"Lecture 3" in page
    assert b"&lt;b&gt;rocks" in page  # HTML is escaped, so notes can't inject scripts
    c.post("/workspaces/1/notes/1/edit", {"title": "Lecture 3 v2", "body": ""})
    assert b"Lecture 3 v2" in c.get("/workspaces/1").data


def test_toggle_via_fetch_returns_json(make_client):
    c = make_client().signup_and_login("alice")
    c.post("/workspaces/1/tasks/new", {"title": "x"})
    resp = c.client.post(
        "/workspaces/1/tasks/1/toggle",
        headers={"X-CSRF-Token": c.token(), "X-Requested-With": "fetch"},
    )
    assert resp.get_json() == {"id": 1, "done": True}


# ---------- permissions ----------

def test_role_ranking():
    assert has_role("owner", "editor")
    assert has_role("editor", "editor")
    assert not has_role("viewer", "editor")
    assert not has_role(None, "viewer")


def test_non_member_gets_404(make_client):
    alice = make_client().signup_and_login("alice")
    bob = make_client().signup_and_login("bob")
    ws = make_shared_workspace(alice)
    assert bob.get(f"/workspaces/{ws}").status_code == 404
    # Bob also can't see Alice's personal workspace (id 1).
    assert bob.get("/workspaces/1").status_code == 404


def test_viewer_can_read_but_not_write(make_client):
    alice = make_client().signup_and_login("alice")
    bob = make_client().signup_and_login("bob")
    ws = make_shared_workspace(alice)
    alice.post(f"/workspaces/{ws}/tasks/new", {"title": "Shared task"})
    alice.post(f"/workspaces/{ws}/members/add", {"username": "bob", "role": "viewer"})

    assert b"Shared task" in bob.get(f"/workspaces/{ws}").data
    assert bob.post(f"/workspaces/{ws}/tasks/new", {"title": "hack"}).status_code == 403
    assert bob.post(f"/workspaces/{ws}/tasks/1/delete").status_code == 403
    assert bob.post(f"/workspaces/{ws}/members/add", {"username": "bob", "role": "owner"}).status_code == 403


def test_editor_can_write_but_not_manage_members(make_client):
    alice = make_client().signup_and_login("alice")
    bob = make_client().signup_and_login("bob")
    make_client().register("carol")
    ws = make_shared_workspace(alice)
    alice.post(f"/workspaces/{ws}/members/add", {"username": "bob", "role": "editor"})

    bob.post(f"/workspaces/{ws}/tasks/new", {"title": "Bob's task"})
    assert b"Bob&#39;s task" in alice.get(f"/workspaces/{ws}").data
    assert bob.post(f"/workspaces/{ws}/members/add", {"username": "carol", "role": "viewer"}).status_code == 403
    assert bob.post(f"/workspaces/{ws}/delete").status_code == 403


def test_cannot_reach_task_in_other_workspace(make_client):
    alice = make_client().signup_and_login("alice")
    bob = make_client().signup_and_login("bob")
    alice.post("/workspaces/1/tasks/new", {"title": "Alice private"})  # task 1 in Alice's personal ws
    # Bob is an owner of his own personal workspace (id 2) and tries task 1 through it.
    assert bob.post("/workspaces/2/tasks/1/delete").status_code == 404
    assert bob.get("/workspaces/2/notes/1").status_code == 404


def test_last_owner_protected(make_client):
    alice = make_client().signup_and_login("alice")
    ws = make_shared_workspace(alice)
    alice.post(f"/workspaces/{ws}/members/1/role", {"role": "viewer"})
    assert b"at least one owner" in alice.get(f"/workspaces/{ws}/members").data
    alice.post(f"/workspaces/{ws}/members/1/remove")
    assert alice.get(f"/workspaces/{ws}").status_code == 200


def test_personal_workspace_cannot_be_shared(make_client):
    alice = make_client().signup_and_login("alice")
    make_client().register("bob")
    alice.post("/workspaces/1/members/add", {"username": "bob", "role": "viewer"})
    assert b"can&#39;t be shared" in alice.get("/workspaces/1/members").data


def test_member_can_leave(make_client):
    alice = make_client().signup_and_login("alice")
    bob = make_client().signup_and_login("bob")
    ws = make_shared_workspace(alice)
    alice.post(f"/workspaces/{ws}/members/add", {"username": "bob", "role": "editor"})
    bob.post(f"/workspaces/{ws}/members/2/remove")
    assert bob.get(f"/workspaces/{ws}").status_code == 404
