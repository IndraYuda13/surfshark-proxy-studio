from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import unquote, urlparse

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from proxy_studio.models import Base


def _sqlite_path_from_url(database_url: str) -> Path | None:
    parsed = urlparse(database_url)
    if parsed.scheme != "sqlite":
        return None

    path = unquote(parsed.path)
    if database_url == "sqlite://" or path in ("", ":memory:", "/:memory:"):
        return None

    if parsed.netloc:
        return Path(f"//{parsed.netloc}{path}")

    if database_url.startswith("sqlite:////"):
        return Path(path[1:])

    if database_url.startswith("sqlite:///"):
        return Path(path.lstrip("/"))

    return Path(path)


def engine_for(database_url: str) -> Engine:
    sqlite_path = _sqlite_path_from_url(database_url)
    if sqlite_path is not None:
        sqlite_path.parent.mkdir(parents=True, exist_ok=True)

    return create_engine(database_url, future=True)


def init_db(database_url: str) -> None:
    engine = engine_for(database_url)
    try:
        Base.metadata.create_all(engine)
    finally:
        engine.dispose()


@contextmanager
def session_scope(database_url: str) -> Iterator[Session]:
    engine = engine_for(database_url)
    session = Session(engine)
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
        engine.dispose()
