"""Database layer: one connection pool + small helper functions.
Every SQL query in the app goes through fetch_all / fetch_one / execute / call_procedure."""
import os
from contextlib import contextmanager

from psycopg2.extras import RealDictCursor
from psycopg2.pool import SimpleConnectionPool

# Change these with environment variables, or edit the defaults below.
DB_CONFIG = dict(
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    dbname=os.getenv("DB_NAME", "hostel_db"),
    user=os.getenv("DB_USER", "postgres"),
    password=os.getenv("DB_PASSWORD", "postgres"),   # <-- your postgres password
)

_pool = None


def _get_pool():
    global _pool
    if _pool is None:
        _pool = SimpleConnectionPool(1, 10, **DB_CONFIG)
    return _pool


@contextmanager
def get_cursor():
    """Borrow a connection, give a dict-style cursor, commit on success, rollback on error."""
    pool = _get_pool()
    conn = pool.getconn()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        pool.putconn(conn)


def fetch_all(sql, params=None):
    """SELECT that returns a list of rows (each row is a dict)."""
    with get_cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def fetch_one(sql, params=None):
    """SELECT that returns one row (dict) or None."""
    with get_cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def execute(sql, params=None):
    """INSERT / UPDATE / DELETE. Returns number of rows changed."""
    with get_cursor() as cur:
        cur.execute(sql, params)
        return cur.rowcount


def call_procedure(name, *args):
    """CALL a stored procedure, e.g. call_procedure('sp_assign_complaint', 3, 2)."""
    placeholders = ", ".join(["%s"] * len(args))
    with get_cursor() as cur:
        cur.execute(f"CALL {name}({placeholders})", args)


def db_error_message(exc):
    """Turn a PostgreSQL error into a short, readable message.
    Our triggers use RAISE EXCEPTION, so their text is shown directly to the user."""
    diag = getattr(exc, "diag", None)
    msg = getattr(diag, "message_primary", None)
    if msg:
        return msg
    return str(exc).split("\n")[0]
