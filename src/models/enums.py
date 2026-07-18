"""Status and type enumerations."""

from enum import Enum


class SaleStatus(str, Enum):
    """Sale lifecycle states."""
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class PayoutStatus(str, Enum):
    """Payout transfer states."""
    INITIATED = "initiated"
    PROCESSING = "processing"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    FAILED = "failed"


class TransactionType(str, Enum):
    """Ledger transaction categories."""
    ADVANCE = "advance"
    FINAL = "final"
    WITHDRAWAL = "withdrawal"


ADVANCE_RATE = 0.10
WITHDRAWAL_COOLDOWN_HOURS = 24
