# CARNET

A productivity platform for students to manage academic tasks, personal notes and shared workspaces, with permission-based access control for collaborative data.

Built with **Python (Flask)**, **SQLite**, **HTML/CSS** and a little **JavaScript**.

![Workspace view](docs/workspace.png)

## Features

- **Accounts** with salted password hashing (Werkzeug scrypt) and session login
- **Personal workspace** created for every user, private by design
- **Shared workspaces** for study groups: invite classmates by username
- **Role-based permissions**: owner, editor, viewer, checked on the server on every request
- **Tasks** with course tags, due dates, filters (open / done / all, by course), sorted by due date
- **Notes** for lecture summaries and study material
- **Tick tasks done without reloading** (JavaScript `fetch`), with a no-JavaScript fallback
- **CSRF protection** on every form
- **18 automated tests** (pytest), including permission and security tests

| Your workspaces | Members & sharing |
|---|---|
| ![Workspaces](docs/workspaces.png) | ![Members](docs/members.png) |

## Run it locally

```bash
git clone https://github.com/Chaniya-R/CARNET.git
cd CARNET
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
flask --app carnet run --debug
```

Open http://127.0.0.1:5000 and sign up. The database is created automatically in `instance/`.

Run the tests:

```bash
pytest
```

## How it works

### Project layout

```
carnet/
  __init__.py      create_app(): builds the Flask app and registers each part
  db.py            one SQLite connection per request
  schema.sql       the tables
  auth.py          sign up, log in, log out, @login_required
  permissions.py   roles and the @require_role decorator
  workspaces.py    workspaces, members and sharing
  tasks.py         task create / edit / toggle / delete
  notes.py         note create / edit / delete
  security.py      CSRF tokens
  templates/       Jinja HTML pages
  static/          CSS and JavaScript
tests/             pytest tests
```

### Data model

```
user ──< membership >── workspace ──< task
          (role)                  └──< note
```

`membership` is a join table: one row per (user, workspace) pair, holding that user's role. That is what makes a workspace shareable: many users can be members of many workspaces.

### Permission system

Roles are ranked: `viewer = 1`, `editor = 2`, `owner = 3`. A view declares the minimum role it needs:

```python
@bp.route("/new", methods=("GET", "POST"))
@login_required
@require_role("editor")
def create(workspace_id):
    ...
```

`require_role` looks up the user's role in that workspace and then:

- **not a member** → `404 Not Found`, so outsiders can't tell the workspace exists
- **role too low** → `403 Forbidden`
- **allowed** → runs the view

Other rules:

- Every task and note query also filters by `workspace_id`. Without that, someone could edit another workspace's task just by changing the id in the URL (an *insecure direct object reference*).
- A workspace always keeps at least one owner.
- Personal workspaces can't be shared or deleted.

### Security

| Risk | How CARNET handles it |
|---|---|
| Stolen database leaks passwords | Only salted hashes are stored |
| SQL injection | Every query uses `?` placeholders, never string formatting |
| Cross-site scripting (XSS) | Jinja escapes all user text in templates |
| Cross-site request forgery (CSRF) | Each form carries a secret token checked on every POST |
| Guessing usernames at login | Same error for wrong username and wrong password |

## What I'd add next

- Email invitations instead of usernames
- Due-date reminders
- Markdown formatting in notes
- PostgreSQL for deployment at scale
