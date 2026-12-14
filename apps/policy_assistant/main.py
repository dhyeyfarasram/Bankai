from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from bankai_core.auth_router import UserOut, router as auth_router
from bankai_core.db import Base, get_db, get_engine
from bankai_core.deps import require_role, get_current_user
from bankai_core.models import Accounts, Role, User
from bankai_core.rag.retriever import Retriever
from bankai_core.rag.chunking import load_corpus

from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field

DOCS_DIR = Path(__file__).resolve().parents[2] / "data" / "docs"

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


@lru_cache
def get_retriever() -> Retriever:
    return Retriever(load_corpus(DOCS_DIR))

class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=300)


@app.post("/search")
def search(body: SearchRequest, user: User = Depends(get_current_user), retriever: Retriever = Depends(get_retriever)):
    hits = retriever.search(body.query, role=user.role)

    return {"results": [{"chunk_id": h.chunk.chunk_id, "title": h.chunk.title, "text": h.chunk.text, "score": round(h.score, 3)} for h in hits]}