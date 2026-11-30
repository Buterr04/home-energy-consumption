from collections.abc import Generator
from pathlib import Path

from fastapi import Request
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import DEFAULT_DATA_SOURCE_ID, get_settings
from app.errors import APIError
from app.security import decode_access_token

settings = get_settings()

# One engine (and session factory) per SQLite file, keyed by resolved path.
# Engines hold a connection pool, so they are created once and reused.
_engines: dict[str, Engine] = {}
_session_factories: dict[str, sessionmaker[Session]] = {}


def _connect_args(url: str | URL) -> dict:
    text = str(url)
    if text.startswith("sqlite"):
        return {"check_same_thread": False}
    return {}


def _attach_sqlite_pragmas(engine: Engine, url: str | URL) -> None:
    if not str(url).startswith("sqlite"):
        return

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_engine_for(url: str | URL) -> Engine:
    engine = create_engine(
        url,
        connect_args=_connect_args(url),
        pool_pre_ping=True,
    )
    _attach_sqlite_pragmas(engine, url)
    return engine


def url_for_path(path: str | Path) -> URL:
    """Build a SQLite URL that is safe for paths containing spaces."""
    return URL.create("sqlite", database=str(Path(path).resolve()))


def engine_for_path(path: str | Path) -> Engine:
    key = str(Path(path).resolve())
    engine = _engines.get(key)
    if engine is None:
        engine = create_engine_for(url_for_path(key))
        _engines[key] = engine
    return engine


def session_for_path(path: str | Path) -> Session:
    key = str(Path(path).resolve())
    factory = _session_factories.get(key)
    if factory is None:
        factory = sessionmaker(
            bind=engine_for_path(key),
            autoflush=False,
            expire_on_commit=False,
        )
        _session_factories[key] = factory
    return factory()


def dispose_path(path: str | Path) -> None:
    """Drop pooled connections for a database file (used after deletion)."""
    key = str(Path(path).resolve())
    _session_factories.pop(key, None)
    engine = _engines.pop(key, None)
    if engine is not None:
        engine.dispose()


engine = create_engine_for(settings.database_url)


SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


def data_source_id_from_request(request: Request) -> str:
    """Resolve the data source bound to the caller's access token."""
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return DEFAULT_DATA_SOURCE_ID
    payload = decode_access_token(token.strip())
    return str(payload.get("ds") or DEFAULT_DATA_SOURCE_ID)


def get_db(request: Request) -> Generator[Session]:
    """Open a session on the data source selected at login."""
    from app.services import datasources

    source_id = data_source_id_from_request(request)
    source = datasources.get_source(source_id)
    if source is None or not source.available:
        raise APIError(
            401,
            "DATASOURCE_UNAVAILABLE",
            "The data source for this session is no longer available. "
            "Please sign in again.",
        )
    db = session_for_path(source.path)
    db.info["data_source_id"] = source.id
    try:
        yield db
    finally:
        db.close()
