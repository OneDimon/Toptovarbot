"""Populate a reproducible test catalog using QA seller profiles."""

import argparse
import json
import os
from random import Random

from psycopg import Error, connect
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from seed_test_users import FIRST_TEST_ID, ROLES, TEST_DB, seed_profiles

PHOTO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAIAAACQkWg2AAAAF0lEQVR4nGPQjVpAEmIY1TCqYcGw1QAAYn0nENi9gqcAAAAASUVORK5CYII="
ADJECTIVES = ("Базовый", "Компактный", "Усиленный", "Дорожный", "Универсальный")
SELLERS = ("seller_a", "seller_b", "all_roles")


def make_catalog(conn, seed: int, count: int, fixed_category_id: int | None) -> dict:
    base_id = FIRST_TEST_ID + seed * len(ROLES)
    users = {role[0]: base_id + index for index, role in enumerate(ROLES)}
    conn.execute("SELECT pg_advisory_xact_lock(%s::bigint)", (base_id,))
    seed_profiles(conn, seed, users)
    categories = conn.execute(
        """
        SELECT id, category_one, category_two, category_three
        FROM categories_product
        WHERE COALESCE(category_one, '') <> '' AND COALESCE(category_two, '') <> ''
          AND COALESCE(category_three, '') <> ''
        ORDER BY id
        """
    ).fetchall()
    if not categories:
        raise ValueError("Загрузите справочник категорий в toptovar_test.")
    specific = next((category for category in categories if category["id"] == fixed_category_id), None)
    if fixed_category_id is None:
        categories = [category for category in categories if category["category_one"] not in {"Тест", "Пустая"}]
        if not categories:
            raise ValueError("Для случайного выбора загрузите категории каталога или укажите --category-id.")
    if fixed_category_id is not None and not specific:
        raise ValueError(f"В справочнике нет полной категории с ID {fixed_category_id}.")

    examples = []
    created = 0
    for index in range(count):
        rng = Random(f"{seed}/{index}")
        category = specific or rng.choice(categories)
        if fixed_category_id is None and index < len(SELLERS):
            category = Random(seed).choice(categories)
        seller_id = users[SELLERS[index % len(SELLERS)]]
        marker = f"QA-PRODUCT:{seed}:{index:04d}."
        product = conn.execute(
            """
            SELECT id, category, category_two, category_three, available FROM product
            WHERE user_id = %s AND starts_with(description, %s)
            ORDER BY id LIMIT 1
            """,
            (seller_id, marker),
        ).fetchone()
        if product and specific and (
            product["category"], product["category_two"], product["category_three"]
        ) != (specific["category_one"], specific["category_two"], specific["category_three"]):
            raise ValueError("Этот seed уже использован для другой категории. Выберите новый --seed.")
        if product is None:
            prefix = f"QA {seed}-{index + 1} {rng.choice(ADJECTIVES)} "
            name = (prefix + category["category_three"])[:100]
            available = index % 5 != 3
            product = conn.execute(
                """
                INSERT INTO product (user_id, name, description, category, category_two, category_three,
                                     price, photo, date_publication, available)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, CURRENT_DATE, %s)
                RETURNING id, category, category_two, category_three, available
                """,
                (seller_id, name, marker + " Синтетический товар для проверки каталога.",
                 category["category_one"], category["category_two"], category["category_three"],
                 rng.randint(100, 25000), PHOTO, available),
            ).fetchone()
            created += 1
        if index < len(SELLERS):
            examples.append({"seller_id": seller_id, **product})

    return {"created": created, "existing": count - created, "examples": examples}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=2020, choices=range(10000), metavar="0..9999")
    parser.add_argument("--count", type=int, default=30, choices=range(1, 1001), metavar="1..1000")
    parser.add_argument("--category-id", type=int, help="Put the entire batch in this catalog category.")
    parser.add_argument("--apply", action="store_true", help="Write fixtures. Default: print the plan only.")
    args = parser.parse_args()
    result = {"mode": "applied" if args.apply else "plan", "seed": args.seed, "count": args.count,
              "requested_category_id": args.category_id}
    if args.apply:
        dsn = os.getenv("CORE_TEST_DATABASE_URL", "")
        try:
            if not dsn or conninfo_to_dict(dsn).get("dbname") != TEST_DB:
                parser.error(f"CORE_TEST_DATABASE_URL must explicitly point to {TEST_DB}.")
            with connect(dsn, row_factory=dict_row) as conn:
                if conn.info.dbname != TEST_DB:
                    parser.error(f"Connected database must be {TEST_DB}.")
                result.update(make_catalog(conn, args.seed, args.count, args.category_id))
        except Error as exc:
            parser.error(exc.diag.message_primary or f"PostgreSQL error: {type(exc).__name__}")
        except ValueError as exc:
            parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
