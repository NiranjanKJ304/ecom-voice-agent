"""
PostgreSQL database connection and connection pool management for ecom_voice_db.

Provides:
- Thread-safe connection pooling via psycopg2.pool.ThreadedConnectionPool.
- Context managers:
    * get_db_connection(): provides a connection that auto-commits on success,
      rolls back on exception, and returns the connection to the pool.
    * get_db_cursor(): provides a cursor (standard tuple or RealDictCursor)
      with the same transactional safety and cleanup.
- Environment variable configuration with fallback to DATABASE_URL.
"""

import os
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Generator, Optional

import psycopg2
from psycopg2 import pool
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

# Ensure .env is loaded from project root or current working directory
_BASE_DIR = Path(__file__).resolve().parent.parent
_ENV_PATH = _BASE_DIR / ".env"
if _ENV_PATH.exists():
    load_dotenv(dotenv_path=_ENV_PATH)
else:
    load_dotenv()

# Global thread-safe connection pool
_pool: Optional[pool.ThreadedConnectionPool] = None
_pool_lock = threading.Lock()


def get_db_config() -> Dict[str, Any]:
    """
    Reads PostgreSQL configuration from environment variables.
    
    Reads discrete variables:
      - POSTGRES_HOST (default: localhost)
      - POSTGRES_PORT (default: 5432)
      - POSTGRES_DB (default: ecom_voice_db)
      - POSTGRES_USER (default: postgres)
      - POSTGRES_PASSWORD
      - POSTGRES_SSLMODE (default: prefer)
      
    Falls back to DATABASE_URL if discrete parameters are not fully provided
    or if DATABASE_URL is explicitly set and discrete variables are missing.
    """
    database_url = os.getenv("DATABASE_URL")
    postgres_host = os.getenv("POSTGRES_HOST")
    postgres_port = os.getenv("POSTGRES_PORT")
    postgres_db = os.getenv("POSTGRES_DB")
    postgres_user = os.getenv("POSTGRES_USER")
    postgres_password = os.getenv("POSTGRES_PASSWORD")
    postgres_sslmode = os.getenv("POSTGRES_SSLMODE")

    # If discrete variables are not provided but DATABASE_URL is set, fallback to DATABASE_URL
    has_discrete_settings = bool(postgres_host or postgres_db or postgres_user or (postgres_password is not None))
    
    if not has_discrete_settings and database_url:
        return {"dsn": database_url}

    # If any required connection setting is missing and DATABASE_URL is set, use DATABASE_URL as fallback
    if (not postgres_host or not postgres_db or not postgres_user) and database_url:
        return {"dsn": database_url}

    # Use discrete environment variables with sensible defaults
    host = postgres_host if postgres_host else "localhost"
    port_str = postgres_port if postgres_port else "5432"
    try:
        port = int(port_str)
    except ValueError:
        port = 5432

    dbname = postgres_db if postgres_db else "ecom_voice_db"
    user = postgres_user if postgres_user else "postgres"

    config: Dict[str, Any] = {
        "host": host,
        "port": port,
        "dbname": dbname,
        "user": user,
    }

    if postgres_password is not None:
        config["password"] = postgres_password

    if postgres_sslmode:
        config["sslmode"] = postgres_sslmode

    return config


def init_pool(minconn: Optional[int] = None, maxconn: Optional[int] = None) -> pool.ThreadedConnectionPool:
    """
    Initializes the global ThreadedConnectionPool if not already initialized.
    Thread-safe.
    """
    global _pool
    with _pool_lock:
        if _pool is not None and not _pool.closed:
            return _pool

        min_c = minconn if minconn is not None else int(os.getenv("POSTGRES_MIN_CONN", "1"))
        max_c = maxconn if maxconn is not None else int(os.getenv("POSTGRES_MAX_CONN", "10"))
        config = get_db_config()

        if "dsn" in config:
            _pool = pool.ThreadedConnectionPool(min_c, max_c, dsn=config["dsn"])
        else:
            _pool = pool.ThreadedConnectionPool(min_c, max_c, **config)

        return _pool


def get_pool() -> pool.ThreadedConnectionPool:
    """
    Returns the active connection pool, initializing it lazily if needed.
    """
    global _pool
    if _pool is None or _pool.closed:
        return init_pool()
    return _pool


def close_pool() -> None:
    """
    Closes all connections in the pool and resets the global instance.
    Useful for clean application shutdown or test teardown.
    """
    global _pool
    with _pool_lock:
        if _pool is not None and not _pool.closed:
            _pool.closeall()
            _pool = None


@contextmanager
def get_db_connection(commit_on_success: bool = True) -> Generator[psycopg2.extensions.connection, None, None]:
    """
    Context manager that leases a connection from the pool.

    - Automatically commits the transaction upon clean block completion (if commit_on_success=True).
    - Automatically rolls back on any exception raised within the block.
    - Always returns the connection back to the pool in the finally block.

    Usage:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1;")
    """
    current_pool = get_pool()
    conn = current_pool.getconn()
    try:
        yield conn
        if commit_on_success:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        current_pool.putconn(conn)


@contextmanager
def get_db_cursor(
    commit_on_success: bool = True,
    dict_cursor: bool = False,
    cursor_factory: Optional[Any] = None,
) -> Generator[psycopg2.extensions.cursor, None, None]:
    """
    Context manager that provides a database cursor from a pooled connection.

    Parameters:
      - commit_on_success (bool): Whether to commit when block exits cleanly (default: True).
      - dict_cursor (bool): If True, yields a RealDictCursor returning rows as dicts.
      - cursor_factory: Custom psycopg2 cursor factory class (overrides dict_cursor).

    Usage:
        # Standard tuple rows
        with get_db_cursor() as cur:
            cur.execute("SELECT id, name FROM products")
            rows = cur.fetchall()

        # Dictionary rows (e.g., {'id': 1, 'name': 'Laptop'})
        with get_db_cursor(dict_cursor=True) as cur:
            cur.execute("SELECT id, name FROM products")
            product = cur.fetchone()
    """
    factory = cursor_factory
    if factory is None and dict_cursor:
        factory = RealDictCursor

    with get_db_connection(commit_on_success=commit_on_success) as conn:
        cursor = conn.cursor(cursor_factory=factory)
        try:
            yield cursor
        finally:
            cursor.close()


def test_connection() -> Dict[str, Any]:
    """
    Tests the database connection, returning connection and server metadata.
    Raises an exception if the connection fails.
    """
    with get_db_cursor(commit_on_success=False) as cur:
        cur.execute("SELECT current_database(), current_user, version(), inet_server_addr(), inet_server_port();")
        row = cur.fetchone()
        return {
            "database": row[0],
            "user": row[1],
            "version": row[2],
            "server_addr": str(row[3]) if row[3] is not None else "localhost",
            "server_port": row[4],
        }
