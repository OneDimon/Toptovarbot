from abc import ABC, abstractmethod
from decimal import Decimal
from typing import Any

from psycopg import Connection


class PaymentService(ABC):
    @abstractmethod
    def handle_event(
        self,
        conn: Connection,
        *,
        user_id: int,
        payment_method: str,
        payment_id: str,
        amount: Decimal,
        status: str,
        description: str | None = None,
        before_wallet_hook=None,
    ) -> dict[str, Any]:
        """Process a payment event transactionally."""
