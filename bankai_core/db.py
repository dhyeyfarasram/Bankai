"""Database engine/session plumbing."""
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from .config import get_settings


class Base(DeclarativeBase):
    pass


def normalize_url(url: str) -> str:
    # Hosts like Render/Neon hand out "postgres://..." but SQLAlchemy
    # needs an explicit driver name.
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg2://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return url


def make_engine(url: str):
    kwargs = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        kwargs["pool_pre_ping"] = True  # free DBs sleep; revive dead connections
    return create_engine(normalize_url(url), **kwargs)


_engine = None
_SessionLocal = None


def _init():
    global _engine, _SessionLocal
    if _engine is None:
        _engine = make_engine(get_settings().database_url)
        _SessionLocal = sessionmaker(bind=_engine, autoflush=False)
    return _engine


def get_engine():
    return _init()


def get_db():
    """FastAPI dependency: one DB session per request, always closed."""
    _init()
    db = _SessionLocal()
    try:
        yield db
    finally:
        db.close()
