"""Advance payout processing."""

import sqlite3
from typing import Dict, List

from src.models.enums import PayoutStatus, TransactionType
from src.repositories.balance_repository import BalanceRepository
from src.repositories.payout_repository import PayoutRepository
from src.repositories.sale_repository import SaleRepository


class AdvancePayoutService:
    """Process 10% advance payouts."""

    def __init__(self, conn: sqlite3.Connection):
        self.sales = SaleRepository(conn)
        self.balances = BalanceRepository(conn)
        self.payouts = PayoutRepository(conn)

    def run_advance_job(self, user_id: str | None = None) -> Dict:
        """Transfer advances for eligible sales."""
        eligible = self.sales.get_pending_without_advance(user_id)
        processed: List[Dict] = []
        skipped: List[Dict] = []
        total_amount = 0.0

        for sale in eligible:
            # prevent duplicate advance
            if self.payouts.advance_exists_for_sale(sale.id):
                skipped.append({"sale_id": sale.id, "reason": "Advance already recorded"})
                continue

            amount = sale.advance_amount
            if amount <= 0:
                skipped.append({"sale_id": sale.id, "reason": "Zero advance amount"})
                continue

            # atomic per-sale update
            self.sales.mark_advance_paid(sale.id, amount)
            if self.sales.get_by_id(sale.id).advance_paid != amount:
                skipped.append({"sale_id": sale.id, "reason": "Concurrent advance detected"})
                continue

            self.payouts.record_advance_ledger(sale.id, sale.user_id, amount)
            self.payouts.create_transaction(
                user_id=sale.user_id,
                amount=amount,
                txn_type=TransactionType.ADVANCE,
                status=PayoutStatus.COMPLETED,
                sale_id=sale.id,
                idempotency_key=f"advance-sale-{sale.id}",
            )
            self.balances.credit(sale.user_id, amount)

            processed.append({"sale_id": sale.id, "user_id": sale.user_id, "amount": amount})
            total_amount += amount

        return {
            "processed_count": len(processed),
            "skipped_count": len(skipped),
            "total_amount": round(total_amount, 2),
            "processed": processed,
            "skipped": skipped,
        }
