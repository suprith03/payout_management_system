"""Payout transaction entity."""

from dataclasses import dataclass
from typing import Optional

from .enums import PayoutStatus, TransactionType


@dataclass
class PayoutTransaction:
    """Money movement record."""
    id: int
    user_id: str
    amount: float
    txn_type: TransactionType
    status: PayoutStatus
    sale_id: Optional[int] = None
    idempotency_key: Optional[str] = None
    failure_reason: Optional[str] = None

    @property
    def is_terminal_failure(self) -> bool:
        """Check recoverable failure."""
        return self.status in {
            PayoutStatus.CANCELLED,
            PayoutStatus.REJECTED,
            PayoutStatus.FAILED,
        }
