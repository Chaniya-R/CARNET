import os
import tempfile

import pytest

from carnet import create_app
from carnet.db import init_db


@pytest.fixture
def app():
    db_fd, db_path = tempfile.mkstemp()
    app = create_app({"TESTING": True, "DATABASE": db_path, "SECRET_KEY": "test"})
    with app.app_context():
        init_db()
    yield app
    os.close(db_fd)
    os.unlink(db_path)


class Client:
    """Wraps Flask's test client and fills in the CSRF token automatically."""

    def __init__(self, app):
        self.client = app.test_client()

    def token(self):
        with self.client.session_transaction() as s:
            s.setdefault("csrf_token", "test-token")
            return s["csrf_token"]

    def get(self, *args, **kwargs):
        return self.client.get(*args, **kwargs)

    def post(self, url, data=None, **kwargs):
        data = dict(data or {})
        data.setdefault("csrf_token", self.token())
        return self.client.post(url, data=data, **kwargs)

    def register(self, username, password="password123"):
        return self.post("/auth/register", {"username": username, "password": password})

    def login(self, username, password="password123"):
        return self.post("/auth/login", {"username": username, "password": password})

    def signup_and_login(self, username):
        self.register(username)
        self.login(username)
        return self


@pytest.fixture
def make_client(app):
    return lambda: Client(app)
