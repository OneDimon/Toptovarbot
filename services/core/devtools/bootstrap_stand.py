import argparse
import json
from pathlib import Path

import psycopg

from core.migrate import apply_migrations, resolve_conninfo

try:
    from core.devtools.seed_qa import main as seed_qa_main
except ImportError:
    seed_qa_main = None


def load_categories(conninfo: str, json_path: Path) -> int:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    inserted = 0
    with psycopg.connect(conninfo) as conn:
        with conn.cursor() as cur:
            for item in data:
                c1 = item.get("category_one") or item.get("CATEGORY_one") or ""
                c2 = item.get("category_two") or item.get("CATEGORY_two") or ""
                c3 = item.get("category_three") or item.get("CATEGORY_three") or ""
                if not c3:
                    continue
                cur.execute(
                    """
                    INSERT INTO categories_product (category_one, category_two, category_three)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (category_three) DO NOTHING
                    """,
                    (c1, c2, c3),
                )
                inserted += cur.rowcount
        conn.commit()
    return inserted


def main() -> None:
    parser = argparse.ArgumentParser(description="Bootstrap Toptovar stand idempotently.")
    parser.add_argument("--dsn", help="Target PostgreSQL DSN")
    parser.add_argument("--database", help="Target PostgreSQL database name")
    parser.add_argument("--skip-seed", action="store_true", help="Skip QA seed")
    args = parser.parse_args()

    conninfo = resolve_conninfo(args.database, args.dsn)
    applied = apply_migrations(conninfo)
    print(f"Migrations applied: {len(applied)}")

    cat_path = Path(__file__).resolve().parent / "categories-toptovar.json"
    if cat_path.is_file():
        inserted = load_categories(conninfo, cat_path)
        print(f"Categories inserted: {inserted}")

    if not args.skip_seed and seed_qa_main is not None:
        import sys

        old_argv = sys.argv
        try:
            sys.argv = ["seed_qa", "--dsn", conninfo]
            seed_qa_main()
        finally:
            sys.argv = old_argv


if __name__ == "__main__":
    main()
