import argparse
import os
from pathlib import Path

import psycopg


def resolve_conninfo(database: str | None, dsn: str | None) -> str:
    if dsn:
        return dsn
    if database:
        base = os.getenv("CORE_DATABASE_URL", "")
        if base and "/" in base.rsplit(":", 1)[-1]:
            prefix = base.rsplit("/", 1)[0]
            return f"{prefix}/{database}"
        return f"postgresql://postgres@127.0.0.1:5432/{database}"
    return os.getenv(
        "CORE_DATABASE_URL",
        os.getenv("DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_bot"),
    )


def apply_migrations(conninfo: str) -> list[str]:
    migrations_dir = Path(__file__).resolve().parent / "migrations"
    sql_files = sorted(migrations_dir.glob("*.sql"))
    applied: list[str] = []

    with psycopg.connect(conninfo) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS core_schema_migrations (
                    version VARCHAR(255) PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
            cur.execute("SELECT version FROM core_schema_migrations")
            existing = {row[0] for row in cur.fetchall()}

            for sql_file in sql_files:
                version = sql_file.name
                if version in existing:
                    continue
                sql = sql_file.read_text(encoding="utf-8")
                cur.execute(sql)
                cur.execute(
                    "INSERT INTO core_schema_migrations (version) VALUES (%s) ON CONFLICT (version) DO NOTHING",
                    (version,),
                )
                applied.append(version)
        conn.commit()
    return applied


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply Toptovar Core SQL migrations.")
    parser.add_argument("--database", help="Target PostgreSQL database name")
    parser.add_argument("--dsn", help="Full PostgreSQL DSN")
    args = parser.parse_args()

    conninfo = resolve_conninfo(args.database, args.dsn)
    applied = apply_migrations(conninfo)
    if applied:
        print(f"Applied migrations: {', '.join(applied)}")
    else:
        print("No pending migrations.")


if __name__ == "__main__":
    main()
