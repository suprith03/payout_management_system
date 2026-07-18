"""Withdrawal request handling."""

import sqlite3
from datetime import datetime
from typing import Dict

from src.models.enums import PayoutStatus
from src.repositories.balance_repository import BalanceRepository
from src.repositories.payout_repository import PayoutRepository


class WithdrawalService:
    """User withdrawal operations."""

    def __init__(self, conn: sqlite3.Connection):
        self.balances = BalanceRepository(conn)
        self.payouts = PayoutRepository(conn)

    def request_withdrawal(
        self,
        user_id: str,
        amount: float,
        idempotency_key: str | None = None,
        now: datetime | None = None,
    ) -> Dict:
        """Initiate user withdrawal."""
        if idempotency_key:
            existing = self.payouts.get_by_idempotency_key(idempotency_key)
            if existing:
                return {
                    "transaction_id": existing.id,
                    "status": existing.status.value,
                    "amount": existing.amount,
                    "message": "Duplicate request returned existing transaction",
                }

        balance = self.balances.get_balance(user_id)
        allowed, reason = balance.can_withdraw(amount, now)
        if not allowed:
            raise ValueError(reason)

        self.balances.debit(user_id, amount)
        txn = self.payouts.create_withdrawal(user_id, amount, idempotency_key)
        withdrawal_at = now.isoformat() if now else None
        self.balances.record_withdrawal_time(user_id, withdrawal_at)

        return {
            "transaction_id": txn.id,
            "user_id": user_id,
            "amount": amount,
            "status": txn.status.value,
            "remaining_balance": self.balances.get_balance(user_id).withdrawable_balance,
        }

    def complete_withdrawal(self, transaction_id: int) -> Dict:
        """Mark withdrawal successful."""
        txn = self.payouts.get_by_id(transaction_id)
        if not txn:
            raise ValueError(f"Transaction {transaction_id} not found")
        if txn.status != PayoutStatus.INITIATED:
            raise ValueError(f"Cannot complete transaction in status {txn.status.value}")

        updated = self.payouts.update_status(transaction_id, PayoutStatus.COMPLETED)
        return {"transaction_id": updated.id, "status": updated.status.value}
