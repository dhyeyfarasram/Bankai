import os
os.environ.setdefault("JWT_SECRET", "test-secret-test-secret-test-secret-1234")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy import create_engine

from apps.policy_assistant.main import app
from bankai_core.db import Base, get_db
from bankai_core.models import Role, User, Accounts
from bankai_core.security import hash_password

PASSWORD = "correct-horse-battery"


@pytest.fixture()
def engine():
    # In-memory SQLite: fresh, isolated DB for every test.
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False},
                        poolclass=StaticPool)
    Base.metadata.create_all(eng)
    return eng


@pytest.fixture()
def client(engine):
    def override_get_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture()
def make_user(engine):
    def _make(email, role=Role.customer, active=True):
        with Session(engine) as db:
            u = User(email=email, password_hash=hash_password(PASSWORD),
                     role=role.value, is_active=active)
            db.add(u)
            db.commit()
            return u.id
    return _make


@pytest.fixture()
def make_account(engine):
    def _make(owner_id, balance_cents=0):
        with Session(engine) as db:
            a = Accounts(owner_id=owner_id, balance_cents=balance_cents)
            db.add(a)
            db.commit()
            return a.id
    return _make

@pytest.fixture()
def login(client):
    def _login(email):
        r = client.post("/auth/login", json={"email": email, "password": PASSWORD})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}
    return _login


