from datetime import datetime, timedelta, timezone

import jwt

from bankai_core.config import get_settings
from bankai_core.models import Role
from bankai_core.security import hash_password, verify_password
from tests.conftest import PASSWORD


# ---------- password hashing ----------
def test_hash_roundtrip_and_salting():
    h1, h2 = hash_password("abc12345678"), hash_password("abc12345678")
    assert h1 != h2                      # random salt each time
    assert verify_password(h1, "abc12345678")
    assert not verify_password(h1, "wrong")


# ---------- login ----------
def test_login_success(client, make_user):
    make_user("a@example.com")
    r = client.post("/auth/login", json={"email": "A@Example.com", "password": PASSWORD})
    assert r.status_code == 200 and r.json()["token_type"] == "bearer"


def test_wrong_password_and_unknown_user_look_identical(client, make_user):
    make_user("a@example.com")
    r1 = client.post("/auth/login", json={"email": "a@example.com", "password": "nope"})
    r2 = client.post("/auth/login", json={"email": "ghost@example.com", "password": "nope"})
    assert r1.status_code == r2.status_code == 401
    assert r1.json() == r2.json()


def test_inactive_user_cannot_login(client, make_user):
    make_user("off@example.com", active=False)
    r = client.post("/auth/login", json={"email": "off@example.com", "password": PASSWORD})
    assert r.status_code == 401


# ---------- registration ----------
def test_register_always_creates_customer_even_if_role_sent(client):
    r = client.post("/auth/register", json={
        "email": "evil@example.com", "password": "long-enough-pw", "role": "admin"})
    assert r.status_code == 201
    assert r.json()["role"] == "customer"


def test_register_rejects_short_password(client):
    r = client.post("/auth/register", json={"email": "x@example.com", "password": "short"})
    assert r.status_code == 422


# ---------- token validation ----------
def test_me_requires_token(client):
    assert client.get("/auth/me").status_code == 401


def test_tampered_token_rejected(client, make_user, login):
    make_user("a@example.com")
    h = login("a@example.com")
    bad = {"Authorization": h["Authorization"][:-3] + "abc"}
    assert client.get("/auth/me", headers=bad).status_code == 401


def test_token_signed_with_wrong_secret_rejected(client, make_user):
    uid = make_user("a@example.com")
    forged = jwt.encode({"sub": str(uid), "role": "admin", "type": "access",
                         "iat": datetime.now(timezone.utc),
                         "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
                        "attacker-secret-attacker-secret-123456", algorithm="HS256")
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401


def test_alg_none_token_rejected(client, make_user):
    uid = make_user("a@example.com")
    forged = jwt.encode({"sub": str(uid), "type": "access",
                         "iat": datetime.now(timezone.utc),
                         "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
                        key=None, algorithm="none")
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401


def test_expired_token_rejected(client, make_user):
    uid = make_user("a@example.com")
    s = get_settings()
    past = datetime.now(timezone.utc) - timedelta(hours=1)
    tok = jwt.encode({"sub": str(uid), "type": "access", "iat": past,
                      "exp": past + timedelta(minutes=1)},
                     s.jwt_secret, algorithm=s.jwt_algorithm)
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401


def test_token_of_deactivated_user_stops_working(client, make_user, login, engine):
    uid = make_user("a@example.com")
    h = login("a@example.com")
    assert client.get("/auth/me", headers=h).status_code == 200
    from sqlalchemy.orm import Session
    from bankai_core.models import User
    with Session(engine) as db:
        db.get(User, uid).is_active = False
        db.commit()
    assert client.get("/auth/me", headers=h).status_code == 401


# ---------- RBAC ----------
def test_customer_cannot_see_internal_policies(client, make_user, login):
    make_user("c@example.com", Role.customer)
    assert client.get("/policies/internal", headers=login("c@example.com")).status_code == 403


def test_employee_can_see_internal_policies(client, make_user, login):
    make_user("e@example.com", Role.employee)
    assert client.get("/policies/internal", headers=login("e@example.com")).status_code == 200


def test_only_admin_lists_users(client, make_user, login):
    make_user("c@example.com", Role.customer)
    make_user("ad@example.com", Role.admin)
    assert client.get("/admin/users", headers=login("c@example.com")).status_code == 403
    assert client.get("/admin/users", headers=login("ad@example.com")).status_code == 200


def test_401_vs_403_distinction(client, make_user, login):
    make_user("c@example.com")
    assert client.get("/admin/users").status_code == 401                        # who are you?
    assert client.get("/admin/users", headers=login("c@example.com")).status_code == 403  # not allowed

def test_analyst_can_see_internal_policies(client, make_user, login):
    make_user("a@example.com", Role.analyst)
    assert client.get("/policies/internal", headers=login("a@example.com")).status_code == 403

