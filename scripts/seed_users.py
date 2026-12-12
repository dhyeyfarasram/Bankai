"""Create one demo user per role.  Usage:
    SEED_PASSWORD='something-long-123' python -m scripts.seed_users
Never seed shared demo passwords into a public deployment."""
import os
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from bankai_core.db import Base, get_engine
from bankai_core.models import Role, User
from bankai_core.security import hash_password

password = os.environ.get("SEED_PASSWORD")
if not password or len(password) < 10:
    sys.exit("Set SEED_PASSWORD (min 10 chars)")

engine = get_engine()
Base.metadata.create_all(engine)
with Session(engine) as db:
    for role in Role:
        email = f"{role.value}@example.com"
        if not db.scalar(select(User).where(User.email == email)):
            db.add(User(email=email, password_hash=hash_password(password),
                        role=role.value))
            print("created", email)
    db.commit()
