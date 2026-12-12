# BankAI – Phase 1: Auth + RBAC foundation

## Run it
    python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    cp .env.example .env        # then put a real JWT_SECRET in it
    python -m pytest -q         # 16 tests should pass
    SEED_PASSWORD='a-long-demo-password' python -m scripts.seed_users
    uvicorn apps.policy_assistant.main:app --reload
    # open http://127.0.0.1:8000/docs

In /docs: POST /auth/login -> copy access_token -> click "Authorize" -> paste it.

## Layout
    bankai_core/   shared package (reused by BOTH projects)
      config.py      env-based settings
      db.py          engine + session dependency
      models.py      User, Role
      security.py    hashing + JWT (pure functions, no FastAPI)
      deps.py        get_current_user (authn) + require_role (authz)
      auth_router.py /auth/register, /auth/login, /auth/me
    apps/policy_assistant/main.py   Project 1 (placeholder RBAC routes for now)
    scripts/seed_users.py           one demo user per role
    tests/                          auth + RBAC test suite
