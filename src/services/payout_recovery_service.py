"""Failed payout recovery logic."""

import sqlite3
from typing import Dict

from src.models.enums import PayoutStatus
from src.repositories.balance_repository import BalanceRepository
from src.repositories.payout_repository import PayoutRepository


class PayoutRecoveryService:
    """Recover failed payout transfers."""

    RECOVERABLE = {
        PayoutStatus.CANCELLED,
        PayoutStatus.REJECTED,
        PayoutStatus.FAILED,
    }

    def __init__(self, conn: sqlite3.Connection):
        self.balances = BalanceRepository(conn)
        self.payouts = PayoutRepository(conn)

    def handle_failed_payout(
        self,
        transaction_id: int,
        failure_status: str,
        failure_reason: str | None = None,
    ) -> Dict:
        """Credit failed payout back."""
        txn = self.payouts.get_by_id(transaction_id)
        if not txn:
            raise ValueError(f"Transaction {transaction_id} not found")

        status = PayoutStatus(failure_status)
        if status not in self.RECOVERABLE:
            raise ValueError(f"Status {failure_status} is not recoverable")

        if txn.status != PayoutStatus.INITIATED:
            raise ValueError(f"Transaction already in terminal state: {txn.status.value}")

        self.payouts.update_status(transaction_id, status, failure_reason)
        new_balance = self.balances.credit(txn.user_id, txn.amount)

        return {
            "transaction_id": transaction_id,
            "user_id": txn.user_id,
            "credited_amount": txn.amount,
            "failure_status": status.value,
            "failure_reason": failure_reason,
            "withdrawable_balance": new_balance,
            "message": "Amount credited back; user may withdraw again",
        }
