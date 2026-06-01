"""База данных системы верификации продавцов.

Верификация = физическая проверка присутствия продавца
на заявленном месте и совпадения его контактов.
Верификатор: грузчик / другой продавец / покупатель.
Бонус верификатору: 5 коинов → начисляется в ЛО.
"""
import uuid
from datetime import datetime, timedelta
from typing import Optional
from database import base


class VerificationDatabase(base.BaseDatabase):

    # ── Инициализация ─────────────────────────────────────────────────────────

    @staticmethod
    async def create_tables():
        """Таблицы создаются через миграцию 29052025_verification_system.sql"""
        pass

    # ── QR-токен ──────────────────────────────────────────────────────────────

    @staticmethod
    async def generate_qr_token(seller_id: int) -> str:
        """Генерирует новый QR-токен для продавца. Инвалидирует старый."""
        token = str(uuid.uuid4()).replace("-", "")
        expires_at = (datetime.now() + timedelta(hours=72)).strftime("%Y-%m-%d %H:%M:%S")
        query = """UPDATE location
                   SET qr_token = %s, qr_token_expires_at = %s,
                       verified = FALSE, verified_at = NULL
                   WHERE USER_ID = %s"""
        await VerificationDatabase.query_database(
            VerificationDatabase(), query, (token, expires_at, seller_id)
        )
        return token

    @staticmethod
    async def get_seller_by_token(token: str) -> Optional[dict]:
        """Получить данные продавца по QR-токену."""
        query = """
            SELECT u.user_id, u.name, u.organization,
                   l.name_of_place, l.sector, l.building,
                   l.floar, l.line, l.place, l.address,
                   l.qr_token, l.qr_token_expires_at,
                   l.verified, l.verified_at
            FROM location l
            JOIN users u ON l.user_id = u.user_id
            WHERE l.qr_token = %s
              AND l.qr_token_expires_at > NOW()
        """
        result = await VerificationDatabase.query_database(
            VerificationDatabase(), query, (token,)
        )
        return result[0] if result else None

    @staticmethod
    async def invalidate_token(seller_id: int):
        """Инвалидировать QR-токен (при смене данных продавца)."""
        query = """UPDATE location
                   SET qr_token = NULL, qr_token_expires_at = NULL,
                       verified = FALSE, verified_at = NULL
                   WHERE USER_ID = %s"""
        await VerificationDatabase.query_database(
            VerificationDatabase(), query, (seller_id,)
        )

    # ── Задания верификации ───────────────────────────────────────────────────

    @staticmethod
    async def create_task(seller_id: int) -> Optional[int]:
        """Создать задание на верификацию. Возвращает ID задания."""
        # Сначала инвалидируем старые истёкшие задания
        await VerificationDatabase.query_database(
            VerificationDatabase(),
            "UPDATE verification_tasks SET status = 'expired' WHERE seller_id = %s AND expires_at < NOW()",
            (seller_id,)
        )
        query = """
            INSERT INTO verification_tasks (seller_id)
            VALUES (%s)
            ON CONFLICT (seller_id, status) DO NOTHING
            RETURNING id
        """
        result = await VerificationDatabase.query_database(
            VerificationDatabase(), query, (seller_id,)
        )
        return result[0]["id"] if result else None

    @staticmethod
    async def get_open_tasks(limit: int = 10) -> list:
        """Открытые задания верификации для верификаторов."""
        query = """
            SELECT vt.*,
                   u.name AS seller_name,
                   l.name_of_place, l.line, l.place, l.address
            FROM verification_tasks vt
            JOIN users u ON vt.seller_id = u.user_id
            JOIN location l ON vt.seller_id = l.user_id
            WHERE vt.status = 'pending'
              AND vt.expires_at > NOW()
            ORDER BY vt.created_at ASC
            LIMIT %s
        """
        return await VerificationDatabase.query_database(
            VerificationDatabase(), query, (limit,)
        )

    @staticmethod
    async def take_task(task_id: int, verifier_id: int) -> bool:
        """Верификатор берёт задание."""
        query = """
            UPDATE verification_tasks
            SET status = 'taken', verifier_id = %s, taken_at = NOW()
            WHERE id = %s AND status = 'pending'
            RETURNING id
        """
        result = await VerificationDatabase.query_database(
            VerificationDatabase(), query, (verifier_id, task_id)
        )
        return bool(result)

    @staticmethod
    async def get_task_by_id(task_id: int) -> Optional[dict]:
        query = "SELECT * FROM verification_tasks WHERE id = %s"
        result = await VerificationDatabase.query_database(
            VerificationDatabase(), query, (task_id,)
        )
        return result[0] if result else None

    @staticmethod
    async def get_active_task_for_verifier(verifier_id: int) -> Optional[dict]:
        """Активное задание которое взял верификатор."""
        query = """
            SELECT vt.*, u.name AS seller_name,
                   l.name_of_place, l.line, l.place, l.address,
                   l.qr_token
            FROM verification_tasks vt
            JOIN users u ON vt.seller_id = u.user_id
            JOIN location l ON vt.seller_id = l.user_id
            WHERE vt.verifier_id = %s AND vt.status = 'taken'
            ORDER BY vt.taken_at DESC LIMIT 1
        """
        result = await VerificationDatabase.query_database(
            VerificationDatabase(), query, (verifier_id,)
        )
        return result[0] if result else None

    # ── Проверка контактов ────────────────────────────────────────────────────

    @staticmethod
    async def save_contact_check(
        task_id: int,
        contact_type: str,
        expected_value: str,
        submitted_value: str,
    ) -> bool:
        """Сохранить результат проверки одного контакта. Возвращает True если совпало."""
        # Сравнение нечувствительное к регистру и пробелам
        is_match = (
            submitted_value.strip().lower() == expected_value.strip().lower()
        )
        query = """
            INSERT INTO verification_contact_checks
              (task_id, contact_type, expected_value, submitted_value, is_match)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT DO NOTHING
        """
        await VerificationDatabase.query_database(
            VerificationDatabase(), query,
            (task_id, contact_type, expected_value, submitted_value, is_match)
        )
        return is_match

    @staticmethod
    async def count_matched_contacts(task_id: int) -> int:
        """Сколько контактов совпало для данного задания."""
        query = """
            SELECT COUNT(*) FROM verification_contact_checks
            WHERE task_id = %s AND is_match = TRUE
        """
        result = await VerificationDatabase.query_database(
            VerificationDatabase(), query, (task_id,)
        )
        return int(result[0][0]) if result else 0

    # ── Завершение верификации ────────────────────────────────────────────────

    @staticmethod
    async def confirm_verification(
        task_id: int,
        seller_id: int,
        verifier_id: int,
        location_photo: str,
        contacts_matched: int,
    ) -> bool:
        """Подтвердить верификацию если совпало 2+ контакта."""
        if contacts_matched < 2:
            return False

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Обновить задание
        await VerificationDatabase.query_database(
            VerificationDatabase(),
            """UPDATE verification_tasks
               SET status = 'confirmed', confirmed_at = %s,
                   contacts_matched = %s, location_photo = %s
               WHERE id = %s""",
            (now, contacts_matched, location_photo, task_id)
        )

        # Поставить verified в location
        await VerificationDatabase.query_database(
            VerificationDatabase(),
            "UPDATE location SET verified = TRUE, verified_at = %s WHERE user_id = %s",
            (now, seller_id)
        )

        return True

    @staticmethod
    async def reject_verification(task_id: int) -> None:
        """Отклонить верификацию (меньше 2 совпадений)."""
        await VerificationDatabase.query_database(
            VerificationDatabase(),
            "UPDATE verification_tasks SET status = 'rejected' WHERE id = %s",
            (task_id,)
        )

    @staticmethod
    async def mark_bonus_paid(task_id: int) -> None:
        await VerificationDatabase.query_database(
            VerificationDatabase(),
            "UPDATE verification_tasks SET bonus_paid = TRUE WHERE id = %s",
            (task_id,)
        )

    # ── Статус верификации продавца ───────────────────────────────────────────

    @staticmethod
    async def is_verified(seller_id: int) -> bool:
        query = "SELECT verified FROM location WHERE user_id = %s"
        result = await VerificationDatabase.query_database(
            VerificationDatabase(), query, (seller_id,)
        )
        return bool(result[0]["verified"]) if result else False

    @staticmethod
    async def get_seller_contacts_for_check(seller_id: int) -> list:
        """Контакты продавца из БД для сравнения при верификации."""
        query = """SELECT contacts_type, contacts FROM contacts WHERE user_id = %s"""
        return await VerificationDatabase.query_database(
            VerificationDatabase(), query, (seller_id,)
        )

    # ── Автоэкспайр ──────────────────────────────────────────────────────────

    @staticmethod
    async def expire_old_tasks() -> int:
        """Помечает истёкшие задания. Запускается планировщиком ежечасно."""
        query = """
            UPDATE verification_tasks
            SET status = 'expired'
            WHERE status IN ('pending', 'taken')
              AND expires_at < NOW()
            RETURNING id
        """
        result = await VerificationDatabase.query_database(
            VerificationDatabase(), query
        )
        return len(result) if result else 0

    @staticmethod
    async def release_stale_taken_tasks() -> None:
        """Освобождает задания взятые но не выполненные за 24ч."""
        query = """
            UPDATE verification_tasks
            SET status = 'pending', verifier_id = NULL, taken_at = NULL
            WHERE status = 'taken'
              AND taken_at < NOW() - INTERVAL '24 hours'
        """
        await VerificationDatabase.query_database(VerificationDatabase(), query)
