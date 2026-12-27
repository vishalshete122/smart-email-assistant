"""SQLAlchemy 2.0 database engine, SQLite WAL/busy-timeout configuration, safe sessions, and bounded lock retry."""

import logging
import random
import time
from typing import Callable, Generator, Optional, TypeVar

from sqlalchemy import create_engine, event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

logger = logging.getLogger(__name__)
T = TypeVar("T")

SQLITE_BUSY_TIMEOUT_MS = 30000
SQLITE_CONNECT_TIMEOUT_SECONDS = 30


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def _is_file_backed_sqlite(database_url: str) -> bool:
    if not database_url.startswith("sqlite"):
        return False
    return database_url not in ("sqlite://", "sqlite:///:memory:") and ":memory:" not in database_url


def configure_sqlite_connection(dbapi_connection, *, is_file_backed: bool = True) -> None:
    """Apply lock-free per-connection SQLite PRAGMAs on every new connection.

    PRAGMA journal_mode=WAL is intentionally NOT executed on every connect event because
    evaluating/switching journal_mode can acquire a database lock. WAL mode is persistent
    in the SQLite header and is enabled once at startup via enable_sqlite_wal_mode().
    """
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute(f"PRAGMA busy_timeout={SQLITE_BUSY_TIMEOUT_MS}")
        if is_file_backed:
            cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA temp_store=MEMORY")
    finally:
        cursor.close()


def enable_sqlite_wal_mode(bind_engine) -> Optional[str]:
    """Enable persistent WAL journal mode once for file-backed SQLite databases.

    Checks the current journal mode first so already-WAL databases acquire zero write locks,
    and retries transient locks with bounded exponential backoff.
    """
    db_url = str(bind_engine.url)
    if not _is_file_backed_sqlite(db_url):
        return None

    def _ensure_wal() -> str:
        with bind_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            current = str(conn.exec_driver_sql("PRAGMA journal_mode").scalar() or "").lower()
            if current == "wal":
                return current
            new_mode = str(conn.exec_driver_sql("PRAGMA journal_mode=WAL").scalar() or "").lower()
            conn.exec_driver_sql("PRAGMA synchronous=NORMAL")
            return new_mode

    try:
        mode = run_with_sqlite_retry(_ensure_wal, operation_name="enable_sqlite_wal_mode")
        logger.info("SQLite journal_mode active: %s (busy_timeout=%dms)", mode, SQLITE_BUSY_TIMEOUT_MS)
        return mode
    except OperationalError as exc:
        logger.warning(
            "Could not switch SQLite journal_mode to WAL right now (%s); continuing with busy_timeout=%dms.",
            type(exc).__name__,
            SQLITE_BUSY_TIMEOUT_MS,
        )
        return None


def _build_engine(database_url: str):
    is_sqlite = database_url.startswith("sqlite")
    connect_args = (
        {"check_same_thread": False, "timeout": SQLITE_CONNECT_TIMEOUT_SECONDS}
        if is_sqlite
        else {}
    )
    eng = create_engine(
        database_url,
        connect_args=connect_args,
        pool_pre_ping=True,
        future=True,
    )
    if is_sqlite:
        file_backed = _is_file_backed_sqlite(database_url)

        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            configure_sqlite_connection(dbapi_connection, is_file_backed=file_backed)

    return eng


def is_sqlite_lock_error(exc: BaseException) -> bool:
    """Return True if the exception represents a transient SQLite lock / busy condition."""
    if not isinstance(exc, OperationalError):
        return False
    orig_msg = str(getattr(exc, "orig", exc)).lower()
    return any(
        token in orig_msg
        for token in (
            "database is locked",
            "database table is locked",
            "database schema is locked",
            "sqlite_busy",
            "locking protocol",
        )
    )


def run_with_sqlite_retry(
    operation: Callable[[], T],
    *,
    db: Optional[Session] = None,
    max_attempts: int = 5,
    base_delay: float = 0.1,
    max_delay: float = 1.5,
    operation_name: str = "db_write",
) -> T:
    """Execute a local DB write operation with bounded exponential backoff on transient SQLite lock errors.

    IMPORTANT: Never wrap non-idempotent external API calls (such as OAuth authorization code exchanges
    or email sends) in this helper—wrap ONLY local database persistence operations.
    """
    attempts = max(1, max_attempts)
    for attempt in range(1, attempts + 1):
        try:
            return operation()
        except OperationalError as exc:
            if db is not None:
                try:
                    db.rollback()
                except Exception:
                    pass
            if not is_sqlite_lock_error(exc) or attempt >= attempts:
                logger.error(
                    "Database operation '%s' failed after %d attempt(s): %s",
                    operation_name,
                    attempt,
                    type(exc).__name__,
                )
                raise
            delay = min(max_delay, base_delay * (2 ** (attempt - 1))) + random.uniform(0.01, 0.05)
            logger.warning(
                "Transient SQLite lock during '%s' (attempt %d/%d); retrying in %.2fs.",
                operation_name,
                attempt,
                attempts,
                delay,
            )
            time.sleep(delay)
    raise RuntimeError(f"Unreachable retry state in {operation_name}")


def safe_commit(db: Session, *, operation_name: str = "db_commit") -> None:
    """Commit the current transaction with bounded retry on transient SQLite lock errors."""
    run_with_sqlite_retry(db.commit, db=db, operation_name=operation_name)


settings = get_settings()
engine = _build_engine(settings.database_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency providing a scoped database session with guaranteed rollback and closure."""
    db = SessionLocal()
    try:
        yield db
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass
        raise
    finally:
        db.close()
