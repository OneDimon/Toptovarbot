import csv
import datetime
import psycopg2
from psycopg2 import sql
from config_data.config import *

ALLOWED_TABLES = frozenset({"referral"})
ALLOWED_REFERRAL_COLUMNS = frozenset(
    {
        "user_id",
        "link",
        "referrer_id",
        "points",
        "group_points",
        "sop",
        "status",
        "last_status",
        "balance",
        "potential_status",
    }
)


def _validate_table(table_name: str) -> str:
    if table_name not in ALLOWED_TABLES:
        raise ValueError(f"Disallowed table name: {table_name}")
    return table_name


def _validate_columns(columns: list[str]) -> list[str]:
    for col in columns:
        if col not in ALLOWED_REFERRAL_COLUMNS:
            raise ValueError(f"Disallowed column name: {col}")
    return columns


class CreaterBackupReferral:
    def create_backup(self):
        today = datetime.date.today().strftime("%Y-%m-%d")
        table_name = _validate_table("referral")
        backup_file = f"backups/referral/{today}_referral_backup.csv"

        connection = psycopg2.connect(
            user=USER, password=PASSWORD, host=HOST, port=PORT, database=DATABASE
        )
        cursor = connection.cursor()

        cursor.execute(
            sql.SQL(
                "SELECT user_id, link, referrer_id, points, group_points, sop, status, last_status, balance, potential_status FROM {}"
            ).format(sql.Identifier(table_name))
        )
        rows = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]

        with open(backup_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(columns)
            writer.writerows(rows)

        connection.close()

    def rebuild_referral(self):
        today = datetime.date.today().strftime("%Y-%m-%d")
        table_name = _validate_table("referral")
        backup_file = f"backups/referral/{today}_referral_backup.csv"

        connection = psycopg2.connect(
            user=USER, password=PASSWORD, host=HOST, port=PORT, database=DATABASE
        )
        cursor = connection.cursor()
        with open(backup_file, "r", encoding="utf-8") as f:
            reader = csv.reader(f)
            columns = _validate_columns(next(reader))
            data = [tuple(row) for row in reader]

        cursor.execute(sql.SQL("DELETE FROM {}").format(sql.Identifier(table_name)))

        placeholders = sql.SQL(", ").join(sql.Placeholder() * len(columns))
        col_identifiers = sql.SQL(", ").join(sql.Identifier(c) for c in columns)
        query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            sql.Identifier(table_name), col_identifiers, placeholders
        )
        cursor.executemany(query, data)

        connection.commit()
        connection.close()
