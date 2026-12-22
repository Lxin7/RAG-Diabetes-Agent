"""Small SQLAlchemy setup: one SQLite database, no extra database service."""
from __future__ import annotations

from flask import current_app
from sqlalchemy import create_engine
from sqlalchemy.orm import scoped_session, sessionmaker


def init_db(app) -> None:
    from .models import Base

    engine = create_engine(
        app.config["DATABASE_URL"],
        connect_args={"check_same_thread": False} if app.config["DATABASE_URL"].startswith("sqlite") else {},
    )
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    app.extensions["db_engine"] = engine
    app.extensions["db_session"] = scoped_session(session_factory)
    Base.metadata.create_all(engine)

    @app.teardown_appcontext
    def remove_session(exc):  # noqa: ANN001
        app.extensions["db_session"].remove()


def get_db():
    """Return the scoped session for the current application context."""
    return current_app.extensions["db_session"]()


class _SessionProxy:
    """Tiny proxy so routes can simply import ``db`` and call session methods."""

    def __getattr__(self, name):
        return getattr(get_db(), name)


db = _SessionProxy()
