"""Open the small SQLite store and apply local migrations atomically."""
from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
import threading

from runtime.errors import BusinessError

BASE = Path(__file__).resolve().parents[1]
DOMAIN = BASE / "domain"

_POOL = {}
_POOL_LOCK = threading.Lock()


def location():
    return Path(os.environ.get("SERVICE_DATABASE", "./data/service.sqlite3"))


def statements(path):
    buffer = []
    for line in path.read_text(encoding="utf-8").splitlines(keepends=True):
        buffer.append(line)
        value = "".join(buffer)
        if sqlite3.complete_statement(value):
            yield value.strip()
            buffer.clear()
    if any(line.strip() and not line.lstrip().startswith("--") for line in buffer):
        raise RuntimeError(f"Incomplete SQL in {path.name}")


def initialize(conn):
    schema = DOMAIN / "schema.sql"
    migrations = sorted((DOMAIN / "migrations").glob("*.sql"))
    keys = [("schema:domain", schema), *((f"schema:{p.name}", p) for p in migrations)]
    known = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='service_metadata'"
    ).fetchone()
    if known:
        applied = {
            row[0]
            for row in conn.execute("SELECT name FROM service_metadata WHERE name LIKE 'schema:%'")
        }
        if all(key in applied or not path.is_file() for key, path in keys):
            return
    conn.execute("BEGIN IMMEDIATE")
    try:
        for sql in statements(BASE / "runtime" / "schema.sql"):
            conn.execute(sql)
        for key, path in keys:
            if not path.is_file() or conn.execute(
                "SELECT 1 FROM service_metadata WHERE name=?", (key,),
            ).fetchone():
                continue
            for sql in statements(path):
                conn.execute(sql)
            conn.execute("INSERT INTO service_metadata VALUES (?, 'applied')", (key,))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def connect(path=None, *, check_same_thread=True):
    path = Path(path) if path is not None else location()
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=8, check_same_thread=check_same_thread)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA busy_timeout=8000")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA journal_mode=WAL")
        # WAL already survives a process crash; NORMAL skips the per-commit fsync
        # so commands stay within their latency budget on slow volumes.
        conn.execute("PRAGMA synchronous=NORMAL")
        initialize(conn)
    except BaseException:
        conn.close()
        raise
    return conn


def _pooled(key):
    with _POOL_LOCK:
        live = {thread.ident for thread in threading.enumerate()}
        for old_key, old_conn in list(_POOL.items()):
            if old_key[0] not in live:
                del _POOL[old_key]
                try:
                    old_conn.close()
                except sqlite3.Error:
                    pass
        conn = _POOL.get(key)
        if conn is None:
            # One open connection per thread keeps the WAL attached, so no command
            # pays the last-connection checkpoint when it would otherwise close.
            conn = connect(key[1], check_same_thread=False)
            _POOL[key] = conn
    return conn


def _discard(key, conn):
    with _POOL_LOCK:
        if _POOL.get(key) is conn:
            del _POOL[key]
    try:
        conn.close()
    except sqlite3.Error:
        pass


def _rollback(conn, key):
    try:
        conn.rollback()
    except sqlite3.Error:
        if key is not None:
            _discard(key, conn)


def close_all():
    with _POOL_LOCK:
        pooled = list(_POOL.values())
        _POOL.clear()
    for conn in pooled:
        try:
            conn.close()
        except sqlite3.Error:
            pass


@contextmanager
def transaction(path=None, *, write=True):
    path = path if path is not None else location()
    pooled = str(path) != ":memory:"
    key = (threading.get_ident(), str(path))
    conn = _pooled(key) if pooled else connect(path)
    try:
        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield conn
        conn.commit()
    except sqlite3.IntegrityError as error:
        _rollback(conn, key if pooled else None)
        raise BusinessError("This record conflicts with persistent constraints", code="constraint") from error
    except BaseException:
        _rollback(conn, key if pooled else None)
        raise
    finally:
        if not pooled:
            conn.close()
