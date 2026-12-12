"""FastAPI dependencies: authentication (get_current_user) and
role-based authorization (require_role)."""
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .db import get_db
from .models import Role, User
from .security import decode_token

_bearer = HTTPBearer(auto_error=False)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise _unauthorized()
    try:
        payload = decode_token(creds.credentials)
        if payload.get("type") != "access":
            raise _unauthorized()
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise _unauthorized()

    user = db.get(User, user_id)
    # The DB is the source of truth: a disabled user or changed role takes
    # effect immediately, not when the token expires.
    if user is None or not user.is_active:
        raise _unauthorized()
    return user


def require_role(*allowed: Role):
    """Dependency factory:  Depends(require_role(Role.admin, Role.analyst))"""
    allowed_values = {r.value for r in allowed}

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_values:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient role")
        return user

    return checker
