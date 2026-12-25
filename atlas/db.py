"""Database connection. Creates tables on first use."""
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from atlas.config import settings


class Base(DeclarativeBase):
    pass


def create_session_factory(url: str | None = None) -> sessionmaker:
    """Connect to the database, create missing tables, and return a session factory."""
    from atlas import models  # noqa: F401  (registers the tables with Base)

    engine = create_engine(url or settings.database_url)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)