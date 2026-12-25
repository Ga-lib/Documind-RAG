"""Postgres access. The schema is applied once per process, on first use."""
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from app.config.settings import settings

SCHEMA = Path(__file__).with_name("schema.sql")
_schema_lock = threading.Lock()
_schema_ready_for: str | None = None


class DatabaseUnavailable(RuntimeError):
    """The database is not configured or cannot be reached."""


def _ensure_schema(url: str, conn: psycopg.Connection) -> None:
    global _schema_ready_for
    if _schema_ready_for == url:
        return
    with _schema_lock:
        if _schema_ready_for == url:
            return
        with conn.transaction():
            # Two instances starting together must not create tables at once.
            conn.execute("select pg_advisory_xact_lock(72012027)")
            conn.execute(SCHEMA.read_text(encoding="utf-8"))
        _schema_ready_for = url


@contextmanager
def connect() -> Iterator[psycopg.Connection]:
    """Open one connection for one unit of work.

    The hosted database sleeps when idle and drops open connections, so a fresh
    connection per request is more reliable here than a long-lived pool.
    """
    url = settings.database_url
    if not url:
        raise DatabaseUnavailable("DATABASE_URL is not set.")
    try:
        with psycopg.connect(
            url, row_factory=dict_row, connect_timeout=15, prepare_threshold=None
        ) as conn:
            _ensure_schema(url, conn)
            yield conn
    except psycopg.OperationalError as exc:
        raise DatabaseUnavailable("The database could not be reached.") from exc


def hit_limit(conn: psycopg.Connection, key: str, limit: int, window_seconds: int) -> bool:
    """Count one attempt and report whether the key is now over its limit."""
    row = conn.execute(
        """
        insert into rate_limits as r (key) values (%(key)s)
        on conflict (key) do update set
          hits = case when r.window_started < now() - make_interval(secs => %(window)s)
                      then 1 else r.hits + 1 end,
          window_started = case when r.window_started < now() - make_interval(secs => %(window)s)
                                then now() else r.window_started end
        returning hits
        """,
        {"key": key, "window": window_seconds},
    ).fetchone()
    conn.commit()  # Count the attempt even when the request fails afterwards.
    return row["hits"] > limit
