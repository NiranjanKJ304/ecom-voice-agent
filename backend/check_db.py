"""
CLI health-check and diagnostics tool for PostgreSQL database connection.

Usage:
    python backend/check_db.py
"""

import os
import sys
from pathlib import Path
from typing import Dict, List, Tuple

# Ensure project root is available on sys.path
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import psycopg2
from psycopg2 import sql
from dotenv import load_dotenv

# Import database module
from backend.db import get_db_connection, get_db_cursor, close_pool, get_db_config

# Required tables to check row counts for
TARGET_TABLES = [
    "products",
    "inventory_stock",
    "orders",
    "inventory_ledger",
    "support_tickets",
]


def validate_environment() -> Tuple[bool, List[str]]:
    """
    Validates that .env exists and required PostgreSQL variables are set.
    Returns (is_valid, error_messages).
    """
    env_file = _PROJECT_ROOT / ".env"
    errors: List[str] = []

    if not env_file.exists():
        errors.append(
            f"Missing .env file at: {env_file}\n"
            f"   Please copy .env.example to .env and configure your database credentials."
        )
        return False, errors

    # Load environment variables
    load_dotenv(dotenv_path=env_file, override=True)

    database_url = os.getenv("DATABASE_URL")
    if database_url:
        # Full URL provided, discrete variables are optional
        return True, []

    # Check discrete variables
    required_vars = {
        "POSTGRES_HOST": os.getenv("POSTGRES_HOST"),
        "POSTGRES_PORT": os.getenv("POSTGRES_PORT"),
        "POSTGRES_DB": os.getenv("POSTGRES_DB"),
        "POSTGRES_USER": os.getenv("POSTGRES_USER"),
    }

    missing = [name for name, val in required_vars.items() if not val or not val.strip()]
    if missing:
        errors.append(f"Missing required environment variable(s): {', '.join(missing)}")

    # Check password status
    password = os.getenv("POSTGRES_PASSWORD")
    if password is None:
        errors.append("POSTGRES_PASSWORD is not set in .env")
    elif password in ("your_postgres_password_here", "your_password_here", ""):
        errors.append(
            "POSTGRES_PASSWORD is set to the default placeholder or empty. "
            "Please update it with your actual PostgreSQL password in .env."
        )

    return (len(errors) == 0), errors


def get_existing_tables() -> Dict[str, bool]:
    """
    Queries information_schema to verify existence of TARGET_TABLES in 'public' schema.
    """
    with get_db_cursor(commit_on_success=False) as cur:
        cur.execute(
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
              AND table_name = ANY(%s);
            """,
            (TARGET_TABLES,),
        )
        existing = {row[0] for row in cur.fetchall()}
        return {table: (table in existing) for table in TARGET_TABLES}


def get_table_row_count(table_name: str) -> int:
    """
    Safely retrieves the row count of an existing table.
    """
    with get_db_cursor(commit_on_success=False) as cur:
        query = sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(table_name))
        cur.execute(query)
        result = cur.fetchone()
        return result[0] if result else 0


def run_checks() -> int:
    """
    Executes environment validation, DB connection test, server metadata extraction,
    and table row counts.
    Returns process exit code (0 for success, 1 for error).
    """
    print("=" * 65)
    print("  PostgreSQL Connection & Health Diagnostic: ecom_voice_db")
    print("=" * 65)

    # 1. Environment Validation
    print("\n[1/3] Validating Environment Variables...")
    env_valid, env_errors = validate_environment()

    if not env_valid:
        print("\n❌ Environment configuration issues detected:")
        for err in env_errors:
            print(f"   • {err}")
        print("\nPlease update your .env file and re-run python backend/check_db.py")
        return 1

    cfg = get_db_config()
    if "dsn" in cfg:
        print("   ✔ Using connection string from DATABASE_URL")
    else:
        print(f"   ✔ Host: {cfg.get('host')}:{cfg.get('port')}")
        print(f"   ✔ Database: {cfg.get('dbname')}")
        print(f"   ✔ User: {cfg.get('user')}")
        print(f"   ✔ SSL Mode: {cfg.get('sslmode', 'default')}")

    # 2. Database Connection Test
    print("\n[2/3] Connecting to PostgreSQL...")
    try:
        with get_db_connection(commit_on_success=False) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT current_database(), current_user, version(), inet_server_addr(), inet_server_port();"
                )
                db_name, user_name, full_version, s_addr, s_port = cur.fetchone()

        short_version = full_version.split("\n")[0] if full_version else "Unknown"
        server_location = f"{s_addr}:{s_port}" if s_addr else f"{cfg.get('host')}:{cfg.get('port')}"

        print("   ✔ Connection established successfully!")
        print(f"   • Connected Database : {db_name}")
        print(f"   • Connected User     : {user_name}")
        print(f"   • Server Location    : {server_location}")
        print(f"   • PostgreSQL Version : {short_version}")

    except psycopg2.OperationalError as e:
        err_msg = str(e).strip()
        print(f"\n❌ Connection failed: OperationalError")
        print(f"   Details: {err_msg}\n")
        print("💡 Diagnostic & Troubleshooting Tips:")

        if "password authentication failed" in err_msg:
            print("   • Authentication failed for the specified user.")
            print("   • Check your POSTGRES_USER and POSTGRES_PASSWORD values in .env.")
        elif "does not exist" in err_msg and cfg.get("dbname"):
            target_db = cfg.get("dbname")
            print(f"   • The database '{target_db}' does not exist on this server.")
            print(f"   • Create it with: CREATE DATABASE {target_db};")
            print(f"     Or via terminal: createdb -U {cfg.get('user', 'postgres')} {target_db}")
        elif "Connection refused" in err_msg or "could not connect" in err_msg:
            print("   • Could not connect to PostgreSQL server.")
            print("   • Ensure PostgreSQL service is running and listening on the specified port.")
        elif "no password supplied" in err_msg:
            print("   • The PostgreSQL server requested password authentication but none was supplied.")
            print("   • Set POSTGRES_PASSWORD in your .env file.")

        return 1
    except Exception as e:
        print(f"\n❌ Unexpected error during connection: {type(e).__name__}: {e}")
        return 1

    # 3. Table Inspection and Row Counts
    print("\n[3/3] Inspecting Required Tables & Row Counts...")
    try:
        table_statuses = get_existing_tables()
        found_count = 0

        for table in TARGET_TABLES:
            exists = table_statuses.get(table, False)
            if exists:
                found_count += 1
                try:
                    count = get_table_row_count(table)
                    print(f"   ✔ [EXISTS] {table:<20} : {count:,} rows")
                except Exception as ex:
                    print(f"   ⚠ [ERROR]  {table:<20} : Error counting rows ({ex})")
            else:
                print(f"   ○ [PENDING] {table:<19} : Table not found (schema migration pending)")

        print("-" * 65)
        print(f"Status: {found_count}/{len(TARGET_TABLES)} required tables are present in '{db_name}'.")
        if found_count < len(TARGET_TABLES):
            print("ℹ  Note: Missing tables are normal if initial database migrations haven't run yet.")
        print("=" * 65)
        print("🎉 All database connection checks passed successfully!")
        print("=" * 65)
        return 0

    except Exception as e:
        print(f"\n❌ Error while checking table rows: {type(e).__name__}: {e}")
        return 1
    finally:
        close_pool()


def main() -> int:
    try:
        return run_checks()
    except KeyboardInterrupt:
        print("\n\nOperation cancelled by user.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
