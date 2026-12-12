import enum
from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from .db import Base
from sqlalchemy import ForeignKey


class Role(str, enum.Enum):
    customer = "customer"
    employee = "employee"   # internal staff (policy docs)
    analyst = "analyst"     # fraud/transaction analyst
    admin = "admin"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default=Role.customer.value)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

class Accounts(Base):
    __tablename__= "accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(Integer,ForeignKey("users.id"), index=True)
    balance_cents: Mapped[int] = mapped_column(Integer, default=0)

