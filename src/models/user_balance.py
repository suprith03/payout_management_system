"""User balance entity."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from .enums import WITHDRAWAL_COOLDOWN_HOURS


@dataclass
class UserBalance:
    """Withdrawable balance tracker."""
    user_id: str
    withdrawable_balance: float
    last_withdrawal_at: Optional[str] = None

    def can_withdraw(self, amount: float, now: datetime | None = None) -> tuple[bool, str]:
        """Validate withdrawal request."""
        current = now or datetime.utcnow()
        if amount <= 0:
            return False, "Withdrawal amount must be positive"
        if amount > self.withdrawable_balance:
            return False, "Insufficient withdrawable balance"
        if self.last_withdrawal_at:
            last = datetime.fromisoformat(self.last_withdrawal_at)
            cooldown = timedelta(hours=WITHDRAWAL_COOLDOWN_HOURS)
            if current - last < cooldown:
                remaining = cooldown - (current - last)
                hours = int(remaining.total_seconds() // 3600) + 1
                return False, f"Withdrawal allowed once every 24 hours. Try again in ~{hours}h"
        return True, "OK"
