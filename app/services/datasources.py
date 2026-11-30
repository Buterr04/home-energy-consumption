"""Registry of SQLite data sources.

The application can serve several independent SQLite files ("data sources").
The original ``app.db`` stays the default source; every CSV import creates a
brand new file under ``data_sources/`` that only contains the ``admin`` user.
The registry keeps a small JSON manifest with the display metadata.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.engine import make_url

from app.config import DEFAULT_DATA_SOURCE_ID, get_settings
from app.database import dispose_path, session_for_path
from app.errors import APIError
from app.scripts.init_db import apply_schema
from app.services.demo import seed_admin_only
from app.services.imports import import_csv

DEFAULT_SOURCE_ID = DEFAULT_DATA_SOURCE_ID
DEFAULT_SOURCE_NAME = "默认数据源"
MANIFEST_FILENAME = "sources.json"
SOURCE_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")


@dataclass(frozen=True)
class DataSource:
    id: str
    name: str
    path: Path
    is_default: bool = False
    created_at: str | None = None
    created_by: str | None = None
    import_filename: str | None = None

    @property
    def available(self) -> bool:
        return self.path.is_file()

    @property
    def filename(self) -> str:
        return self.path.name


def _settings():
    return get_settings()


def sources_dir() -> Path:
    directory = Path(_settings().data_sources_dir)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def manifest_path() -> Path:
    return sources_dir() / MANIFEST_FILENAME


def default_database_path() -> Path:
    url = make_url(_settings().database_url)
    if not url.drivername.startswith("sqlite"):
        raise APIError(
            500,
            "DATASOURCE_CONFIG_INVALID",
            "Only SQLite data sources are supported.",
        )
    if not url.database:
        raise APIError(
            500,
            "DATASOURCE_CONFIG_INVALID",
            "DATABASE_URL does not point to a database file.",
        )
    return Path(url.database).expanduser().resolve()


def default_source() -> DataSource:
    return DataSource(
        id=DEFAULT_SOURCE_ID,
        name=DEFAULT_SOURCE_NAME,
        path=default_database_path(),
        is_default=True,
    )


def _read_manifest() -> list[dict]:
    path = manifest_path()
    if not path.is_file():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    entries = payload.get("sources") if isinstance(payload, dict) else None
    if not isinstance(entries, list):
        return []
    return [entry for entry in entries if isinstance(entry, dict)]


def _write_manifest(entries: list[dict]) -> None:
    path = manifest_path()
    payload = {"version": 1, "sources": entries}
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    os.replace(temporary, path)


def _to_source(entry: dict) -> DataSource | None:
    source_id = str(entry.get("id") or "").strip()
    if not SOURCE_ID_PATTERN.match(source_id):
        return None
    filename = str(entry.get("filename") or f"{source_id}.db")
    return DataSource(
        id=source_id,
        name=str(entry.get("name") or source_id),
        path=(sources_dir() / Path(filename).name).resolve(),
        created_at=entry.get("created_at"),
        created_by=entry.get("created_by"),
        import_filename=entry.get("import_filename"),
    )


def list_sources() -> list[DataSource]:
    sources = [default_source()]
    for entry in _read_manifest():
        source = _to_source(entry)
        if source is not None:
            sources.append(source)
    return sources


def get_source(source_id: str | None) -> DataSource | None:
    wanted = (source_id or DEFAULT_SOURCE_ID).strip() or DEFAULT_SOURCE_ID
    if wanted == DEFAULT_SOURCE_ID:
        return default_source()
    for entry in _read_manifest():
        if str(entry.get("id")) == wanted:
            return _to_source(entry)
    return None


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug[:32]


def _allocate_id(name: str) -> str:
    base = _slugify(name)
    if not base:
        # Names without ASCII letters (for example Chinese) still need a
        # readable, stable id: fall back to a creation timestamp.
        base = f"ds-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    existing = {source.id for source in list_sources()}
    candidate = base
    index = 2
    while candidate in existing or (sources_dir() / f"{candidate}.db").exists():
        candidate = f"{base}-{index}"
        index += 1
    return candidate


def _counts(path: Path) -> tuple[int, int]:
    """Return (households, readings) for a database file, read-only."""
    try:
        connection = sqlite3.connect(
            f"file:{path.as_posix()}?mode=ro", uri=True, timeout=5
        )
    except sqlite3.Error:
        return (0, 0)
    try:
        households = int(
            connection.execute("SELECT COUNT(*) FROM households").fetchone()[0]
        )
        readings = int(
            connection.execute("SELECT COUNT(*) FROM energy_readings").fetchone()[0]
        )
        return (households, readings)
    except sqlite3.Error:
        return (0, 0)
    finally:
        connection.close()


def describe(source: DataSource, *, with_counts: bool = True) -> dict:
    household_count = 0
    reading_count = 0
    if with_counts and source.available:
        household_count, reading_count = _counts(source.path)
    return {
        "id": source.id,
        "name": source.name,
        "is_default": source.is_default,
        "available": source.available,
        "created_at": source.created_at,
        "created_by": source.created_by,
        "import_filename": source.import_filename,
        "household_count": household_count,
        "reading_count": reading_count,
    }


def describe_all(*, with_counts: bool = True) -> list[dict]:
    return [
        describe(source, with_counts=with_counts) for source in list_sources()
    ]


def _discard_database(path: Path) -> None:
    dispose_path(path)
    for candidate in (path, Path(f"{path}-wal"), Path(f"{path}-shm")):
        try:
            candidate.unlink()
        except FileNotFoundError:
            continue
        except OSError:
            continue


def _provision(
    *, name: str, created_by: str | None, import_filename: str | None
) -> DataSource:
    """Create the SQLite file with the business schema and a single admin."""
    source_id = _allocate_id(name)
    path = (sources_dir() / f"{source_id}.db").resolve()
    apply_schema(path)

    db = session_for_path(path)
    try:
        seed_admin_only(db)
        db.commit()
    except Exception:
        db.rollback()
        db.close()
        _discard_database(path)
        raise
    else:
        db.close()

    return DataSource(
        id=source_id,
        name=name.strip()[:60],
        path=path,
        created_at=datetime.now(UTC).astimezone().isoformat(timespec="seconds"),
        created_by=created_by,
        import_filename=import_filename,
    )


def _register(source: DataSource) -> DataSource:
    entries = [
        entry
        for entry in _read_manifest()
        if str(entry.get("id")) != source.id
    ]
    entries.append(
        {
            "id": source.id,
            "name": source.name,
            "filename": source.filename,
            "created_at": source.created_at,
            "created_by": source.created_by,
            "import_filename": source.import_filename,
        }
    )
    _write_manifest(entries)
    return source


def delete_source(source_id: str) -> DataSource:
    """Unregister a data source and delete its SQLite files.

    The engine pool is disposed first so Windows releases the file handle; the
    manifest entry is removed only after the files are gone, so a failed delete
    leaves a consistent registry.
    """
    source = get_source(source_id)
    if source is None:
        raise APIError(
            404, "DATASOURCE_NOT_FOUND", "The data source does not exist."
        )
    if source.is_default:
        raise APIError(
            400,
            "DATASOURCE_DEFAULT_PROTECTED",
            "The default data source cannot be deleted.",
        )

    dispose_path(source.path)
    failure: OSError | None = None
    for _ in range(6):
        try:
            for candidate in (
                source.path,
                Path(f"{source.path}-wal"),
                Path(f"{source.path}-shm"),
            ):
                candidate.unlink(missing_ok=True)
            failure = None
            break
        except OSError as exc:
            failure = exc
            time.sleep(0.25)
    if failure is not None:
        raise APIError(
            409,
            "DATASOURCE_DELETE_FAILED",
            "The data source file is still in use; try again in a moment.",
        ) from failure

    _write_manifest(
        [
            entry
            for entry in _read_manifest()
            if str(entry.get("id")) != source.id
        ]
    )
    return source


def create_source_from_csv(
    *,
    name: str,
    filename: str,
    raw_content: bytes | str,
    created_by: str | None = None,
) -> tuple[DataSource, dict]:
    """Import a CSV into a brand new SQLite data source.

    The new database contains the business schema, a single ``admin`` account
    and the imported readings. It is registered only after the import
    succeeded; a failed import leaves no file behind.
    """
    label = (name or "").strip() or Path(filename).stem or "新数据源"
    if len(label) > 60:
        raise APIError(
            422, "VALIDATION_ERROR", "Data source name is too long."
        )

    source = _provision(
        name=label, created_by=created_by, import_filename=filename
    )
    try:
        db = session_for_path(source.path)
        try:
            summary = import_csv(
                db, filename=filename, raw_content=raw_content
            )
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    except Exception:
        _discard_database(source.path)
        raise

    if int(summary.get("inserted_rows") or 0) <= 0:
        # An empty data source cannot be used by the UI; fail loudly instead of
        # registering a database nobody can display.
        _discard_database(source.path)
        raise APIError(
            400,
            "IMPORT_EMPTY",
            "The CSV did not contain any importable rows; "
            "no data source was created.",
        )

    return _register(source), summary
