from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from bankai_core.auth_router import UserOut, router as auth_router
from bankai_core.db import Base, get_db, get_engine
from bankai_core.deps import require_role
from bankai_core.models import Accounts, Role, User


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(get_engine())  # fine for learning; Alembic later
    yield


app = FastAPI(title="Policy Assistant", lifespan=lifespan)
app.include_router(auth_router)


@app.get("/health")
def health():
    return {"status": "ok"}


# --- Placeholder routes that exist only to demonstrate RBAC ---------------
@app.get("/policies/public")
def public_policies(user: User = Depends(require_role(
        Role.customer, Role.employee, Role.admin))):
    return {"docs": ["Fee schedule", "Savings account terms"]}


@app.get("/policies/internal")
def internal_policies(user: User = Depends(require_role(
        Role.employee, Role.admin))):
    return {"docs": ["KYC escalation procedure", "Dispute handling SOP"]}


@app.get("/admin/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db),
               _: User = Depends(require_role(Role.admin))):
    return [UserOut(id=u.id, email=u.email, role=u.role)
            for u in db.scalars(select(User))]

@app.get("/get/accounts/{account_id}")
def get_accounts(user: User = Depends(require_role(Role.customer)), account_id: int = None, db: Session = Depends(get_db)):
    acct = db.scalars(select(Accounts).where(Accounts.id==account_id,Accounts.owner_id == user.id)).first()
    if not acct:
        raise HTTPException(status_code=404, detail="Account not found")
    return {"account_id": acct.id, "balance_cents": acct.balance_cents}