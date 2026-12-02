"""SQLAlchemy session plumbing for persistent API services.

Current business services still use an in-memory compatibility kernel. New
database-backed repositories should depend on ``get_db`` rather than creating
their own engines.
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

_engine_options = {"pool_pre_ping": True}
if settings.DATABASE_URL.startswith(("postgresql://", "postgresql+")):
    _engine_options.update(pool_size=20, max_overflow=10)
elif settings.DATABASE_URL.startswith("sqlite:"):
    _engine_options["connect_args"] = {"check_same_thread": False}

engine = create_engine(settings.DATABASE_URL, **_engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db():
    session: Session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
