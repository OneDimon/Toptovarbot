"""Create reproducible Toptovar fixtures in the isolated PostgreSQL test database."""

import argparse
import json
import os
from random import Random

from psycopg import Connection, Error, connect
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from core.delivery.operations import create_delivery
from core.delivery.schemas import CreateDeliveryRequest
from core.seller.operations import add_seller_contact, save_location
from core.seller.schemas import ContactCreateRequest, LocationPayload
from core.survey.operations import respond_to_assignment
from core.survey.schemas import SellerRespondRequest
from core.users.roles import get_role_settings, update_loader_settings
from core.users.schemas import LoaderLocationUpdate

FIRST_TEST_ID = 990000700000
TEST_DB = "toptovar_test"
ROLES = (
    ("buyer", "buyer", ("buyer",), None),
    ("other_buyer", "buyer", ("buyer",), None),
    ("seller_a", "seller", ("seller",), None),
    ("seller_b", "seller", ("seller",), None),
    ("loader_active_a", "loader", ("loader",), 30),
    ("loader_active_b", "loader", ("loader",), 30),
    ("loader_expired", "loader", ("loader",), -7),
    ("all_roles", "buyer", ("buyer", "seller", "loader"), None),
    ("new_user", None, (), None),
    ("admin", "buyer", ("buyer",), None),
)


def seed_profiles(conn: Connection, seed: int, users: dict[str, int]) -> None:
    rng = Random(seed)
    for label, active_role, ready_roles, subscription_days in ROLES:
        user_id = users[label]
        name = f"QA {seed}/{label}"
        row = conn.execute("SELECT name FROM users WHERE user_id = %s", (user_id,)).fetchone()
        if row:
            if row["name"] != name:
                raise ValueError(f"ID {user_id} уже занят. Выберите другой --seed.")
            continue

        phone = f"+7000{str(user_id)[-7:]}" if ready_roles else None
        city = rng.choice(("Москва", "Казань", "Тверь")) if "buyer" in ready_roles else None
        conn.execute(
            """
            INSERT INTO users (user_id, name, city, tfone, offerta, rights, active_role,
                               organization, subscription, date_end_subscription)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s,
                    CURRENT_TIMESTAMP + %s * interval '1 day')
            """,
            (user_id, name, city, phone, bool(ready_roles), "admin" if label == "admin" else "user",
             active_role, f"ИП Тест {seed}" if "seller" in ready_roles else None,
             subscription_days is not None and subscription_days > 0, subscription_days),
        )
        if "seller" in ready_roles:
            save_location(conn, user_id, LocationPayload(
                name_of_place="Склад QA", address=f"Тестовая улица, {rng.randint(1, 80)}",
                sector="А", line=str(rng.randint(1, 12)),
            ))
            add_seller_contact(conn, user_id, ContactCreateRequest(
                contacts_type="telegram", contacts=f"@qa_{seed}_{label}",
            ), idempotency_key="")
        if "loader" in ready_roles:
            update_loader_settings(conn, user_id, LoaderLocationUpdate(
                name_of_place="Склад QA", address="Тестовая улица, 12",
                floar=str(rng.randint(0, 3)), lines=["1", "4", "8"],
            ))

        profiles = get_role_settings(conn, user_id)
        for role in ("buyer", "seller", "loader"):
            if getattr(profiles, role).ready != (role in ready_roles):
                raise ValueError(f"Неожиданная готовность профиля {label}, роль {role}.")


def seed_catalog(conn: Connection, seed: int, users: dict[str, int]) -> dict:
    categories = conn.execute(
        """
        SELECT id, category_one, category_two, category_three FROM categories_product
        WHERE COALESCE(category_one, '') <> '' AND COALESCE(category_two, '') <> ''
          AND COALESCE(category_three, '') <> ''
        ORDER BY id
        """
    ).fetchall()
    if not categories:
        raise ValueError("Загрузите справочник категорий в toptovar_test.")
    survey = conn.execute(
        "SELECT category_id FROM core_surveys WHERE result_hash = %s", (f"qa-seed-{seed}",),
    ).fetchone()
    category = next((row for row in categories if survey and row["id"] == survey["category_id"]), None)
    if category is None:
        category = Random(seed).choice(categories)

    for index, label in enumerate(("seller_a", "seller_b"), start=1):
        conn.execute(
            """
            INSERT INTO product (user_id, name, description, category, category_two, category_three,
                                 price, photo, date_publication, available)
            SELECT %(user_id)s::bigint, %(name)s::varchar, 'Тестовый товар', %(category_one)s, %(category_two)s,
                   %(category_three)s, %(price)s, '', CURRENT_DATE, TRUE
            WHERE NOT EXISTS (SELECT 1 FROM product WHERE user_id = %(user_id)s AND name = %(name)s)
            """,
            {**category, "user_id": users[label], "name": f"QA {seed} товар {index}",
             "price": Random(seed + index).randint(300, 4500)},
        )
    return category


def seed_survey(conn: Connection, seed: int, users: dict[str, int], category: dict) -> int:
    result_hash = f"qa-seed-{seed}"
    survey = conn.execute(
        """
        INSERT INTO core_surveys (buyer_id, category_id, category_name, product_name, status, result_hash)
        VALUES (%s, %s, %s, %s, 'active', %s)
        ON CONFLICT (result_hash) DO NOTHING RETURNING id
        """,
        (users["buyer"], category["id"], category["category_three"], f"QA {seed} опрос", result_hash),
    ).fetchone()
    if survey is None:
        return conn.execute(
            "SELECT id FROM core_surveys WHERE result_hash = %s", (result_hash,),
        ).fetchone()["id"]

    for label in ("seller_a", "seller_b"):
        seller_id = users[label]
        assignment = conn.execute(
            "INSERT INTO core_survey_assignments (survey_id, seller_id) VALUES (%s, %s) RETURNING id",
            (survey["id"], seller_id),
        ).fetchone()
        if label == "seller_a":
            respond_to_assignment(conn, assignment_id=assignment["id"], seller_id=seller_id,
                                  payload=SellerRespondRequest(response_type="in_stock", price=1250, quantity=3))
    return survey["id"]


def seed_deliveries(conn: Connection, seed: int, users: dict[str, int]) -> dict[str, int]:
    deliveries = {}
    for status, buyer, loader in (
        ("new", "buyer", None),
        ("in_progress", "buyer", "loader_active_a"),
        ("done", "other_buyer", "loader_active_b"),
    ):
        description = f"QA {seed} отгрузка {status}"
        existing = conn.execute(
            "SELECT id FROM delivery_order WHERE buyer_id = %s AND description = %s ORDER BY id LIMIT 1",
            (users[buyer], description),
        ).fetchone()
        if existing:
            deliveries[status] = existing["id"]
            continue
        order = create_delivery(
            conn, users[buyer],
            CreateDeliveryRequest(description=description, address_from="Тестовый склад, ряд 1",
                                  address_to="Тестовый склад, ряд 8"),
            key=f"qa-seed-{seed}-{status}",
        )
        if loader:
            conn.execute(
                """
                UPDATE delivery_order SET status = %s, loader_id = %s, taken_at = CURRENT_TIMESTAMP,
                    in_progress_at = CURRENT_TIMESTAMP,
                    done_at = CASE WHEN %s = 'done' THEN CURRENT_TIMESTAMP END
                WHERE id = %s
                """,
                (status, users[loader], status, order.id),
            )
        deliveries[status] = order.id
    return deliveries


def seed_legacy_data(conn: Connection, seed: int, users: dict[str, int]) -> dict[str, bool]:
    tables = conn.execute(
        """SELECT to_regclass('coins_wallet') IS NOT NULL AS wallet,
                  to_regclass('referral') IS NOT NULL AS referral"""
    ).fetchone()
    if tables["wallet"]:
        for label in ("buyer", "seller_a", "loader_active_a"):
            conn.execute(
                """INSERT INTO coins_wallet (user_id, coins_balance) VALUES (%s, %s)
                   ON CONFLICT (user_id) DO NOTHING""",
                (users[label], Random(f"{seed}/{label}").randint(50, 350)),
            )

    if tables["referral"]:
        for member, sponsor in (("other_buyer", "buyer"), ("seller_b", "buyer"), ("seller_a", "seller_b")):
            conn.execute(
                """
                INSERT INTO referral (user_id, referrer_id, link, status)
                SELECT %s::bigint, %s, %s, 'ASSISTANT'
                WHERE NOT EXISTS (SELECT 1 FROM referral WHERE user_id = %s)
                """,
                (users[member], users[sponsor], f"https://example.invalid/qa/{users[member]}", users[member]),
            )
    return tables


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=2020, choices=range(10000), metavar="0..9999")
    parser.add_argument("--apply", action="store_true", help="Write fixtures. Default: print the plan only.")
    args = parser.parse_args()
    base_id = FIRST_TEST_ID + args.seed * len(ROLES)
    users = {label: base_id + offset for offset, (label, *_) in enumerate(ROLES)}
    result = {"seed": args.seed, "users": users, "survey_hash": f"qa-seed-{args.seed}"}

    if args.apply:
        dsn = os.getenv("CORE_TEST_DATABASE_URL", "")
        try:
            if not dsn or conninfo_to_dict(dsn).get("dbname") != TEST_DB:
                parser.error(f"CORE_TEST_DATABASE_URL must explicitly point to {TEST_DB}.")
            with connect(dsn, row_factory=dict_row) as conn:
                if conn.info.dbname != TEST_DB:
                    parser.error(f"Connected database must be {TEST_DB}.")
                conn.execute("SELECT pg_advisory_xact_lock(%s::bigint)", (base_id,))
                seed_profiles(conn, args.seed, users)
                category = seed_catalog(conn, args.seed, users)
                result["category"] = category
                result["survey_id"] = seed_survey(conn, args.seed, users, category)
                result["deliveries"] = seed_deliveries(conn, args.seed, users)
                result["legacy_tables_available"] = seed_legacy_data(conn, args.seed, users)
        except Error as exc:
            parser.error(exc.diag.message_primary or f"PostgreSQL error: {type(exc).__name__}")
        except ValueError as exc:
            parser.error(str(exc))

    result["mode"] = "applied" if args.apply else "plan"
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
