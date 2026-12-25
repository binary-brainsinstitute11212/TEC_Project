"""One-command MySQL database setup:
1. Connects to MySQL server (using backend/.env credentials)
2. Executes database/schema.sql (creates `smartattend`, `users`, and `attendance`)
3. Seeds sample records idempotently via seed.py
4. Prints table verification counts

Run with:
    .venv\\Scripts\\python.exe setup_db.py
"""

from __future__ import annotations

from pathlib import Path

import pymysql

from app.config import settings
from seed import seed

SCHEMA_FILE = Path(__file__).resolve().parents[1] / "database" / "schema.sql"


def _strip_comments_and_split(sql: str) -> list[str]:
    lines = [
        line
        for line in sql.splitlines()
        if not line.strip().startswith("--")
    ]
    cleaned = "\n".join(lines)
    return [stmt.strip() for stmt in cleaned.split(";") if stmt.strip()]


def main() -> None:
    print(f"[Setup] Connecting to MySQL at {settings.db_host}:{settings.db_port} as '{settings.db_user}'...")
    conn = pymysql.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_password,
        charset="utf8mb4",
        autocommit=True,
    )

    statements = _strip_comments_and_split(SCHEMA_FILE.read_text(encoding="utf-8"))
    with conn:
        with conn.cursor() as cur:
            for stmt in statements:
                cur.execute(stmt)
    print(f"[Setup] Executed {SCHEMA_FILE.name} ({len(statements)} statements).")

    seed()

    verify_conn = pymysql.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_password,
        database=settings.db_name,
        charset="utf8mb4",
        autocommit=True,
    )
    with verify_conn:
        with verify_conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM users")
            user_count = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM attendance")
            att_count = cur.fetchone()[0]
            cur.execute(
                "SELECT type, status, COUNT(*) FROM attendance GROUP BY type, status ORDER BY type, status"
            )
            breakdown = cur.fetchall()

    print(f"[Setup] Verified database '{settings.db_name}':")
    print(f"  - users rows     : {user_count}")
    print(f"  - attendance rows: {att_count}")
    for req_type, status, cnt in breakdown:
        print(f"      {req_type:<7} / {status:<8}: {cnt}")


if __name__ == "__main__":
    main()
