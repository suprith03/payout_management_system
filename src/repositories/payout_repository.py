"""Payout transaction persistence."""

import sqlite3
from typing import List, Optional

from src.models.enums import PayoutStatus, TransactionType
from src.models.payout_transaction import PayoutTransaction


class PayoutRepository:
    """Payout ledger access."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def _row_to_txn(self, row: sqlite3.Row) -> PayoutTransaction:
        """Map DB row to entity."""
        return PayoutTransaction(
            id=row["id"],
            user_id=row["user_id"],
            amount=row["amount"],
            txn_type=TransactionType(row["txn_type"]),
            status=PayoutStatus(row["status"]),
            sale_id=row["sale_id"],
            idempotency_key=row["idempotency_key"],
            failure_reason=row["failure_reason"],
        )

    def create_transaction(
        self,
        user_id: str,
        amount: float,
        txn_type: TransactionType,
        status: PayoutStatus = PayoutStatus.COMPLETED,
        sale_id: int | None = None,
        idempotency_key: str | None = None,
    ) -> PayoutTransaction:
        """Insert payout record."""
        cursor = self.conn.execute(
            """
            INSERT INTO payout_transactions
            (user_id, amount, txn_type, status, sale_id, idempotency_key, completed_at)
            VALUES (?, ?, ?, ?, ?, ?, CASE WHEN ? = 'completed' THEN datetime('now') ELSE NULL END)
            """,
            (user_id, amount, txn_type.value, status.value, sale_id, idempotency_key, status.value),
        )
        return self.get_by_id(cursor.lastrowid)

    def get_by_id(self, txn_id: int) -> Optional[PayoutTransaction]:
        """Fetch transaction by ID."""
        row = self.conn.execute(
            "SELECT * FROM payout_transactions WHERE id = ?", (txn_id,)
        ).fetchone()
        return self._row_to_txn(row) if row else None

    def get_by_idempotency_key(self, key: str) -> Optional[PayoutTransaction]:
        """Fetch by idempotency key."""
        row = self.conn.execute(
            "SELECT * FROM payout_transactions WHERE idempotency_key = ?",
            (key,),
        ).fetchone()
        return self._row_to_txn(row) if row else None

    def record_advance_ledger(self, sale_id: int, user_id: str, amount: float) -> None:
        """Insert advance ledger entry."""
        self.conn.execute(
            """
            INSERT INTO advance_payout_ledger (sale_id, user_id, amount, status)
            VALUES (?, ?, ?, 'completed')
            """,
            (sale_id, user_id, amount),
        )

    def advance_exists_for_sale(self, sale_id: int) -> bool:
        """Check duplicate advance."""
        row = self.conn.execute(
            "SELECT 1 FROM advance_payout_ledger WHERE sale_id = ?",
            (sale_id,),
        ).fetchone()
        return row is not None

    def create_withdrawal(
        self,
        user_id: str,
        amount: float,
        idempotency_key: str | None = None,
    ) -> PayoutTransaction:
        """Create withdrawal transaction."""
        cursor = self.conn.execute(
            """
            INSERT INTO payout_transactions
            (user_id, amount, txn_type, status, idempotency_key)
            VALUES (?, ?, 'withdrawal', 'initiated', ?)
            """,
            (user_id, amount, idempotency_key),
        )
        return self.get_by_id(cursor.lastrowid)

    def update_status(
        self,
        txn_id: int,
        status: PayoutStatus,
        failure_reason: str | None = None,
    ) -> PayoutTransaction:
        """Update transaction status."""
        self.conn.execute(
            """
            UPDATE payout_transactions
            SET status = ?, failure_reason = ?, updated_at = datetime('now'),
                completed_at = CASE WHEN ? IN ('completed','cancelled','rejected','failed')
                               THEN datetime('now') ELSE completed_at END
            WHERE id = ?
            """,
            (status.value, failure_reason, status.value, txn_id),
        )
        return self.get_by_id(txn_id)

    def record_reconciliation(
        self,
        sale_id: int,
        admin_id: str,
        old_status: str,
        new_status: str,
        final_adjustment: float,
    ) -> None:
        """Audit reconciliation action."""
        self.conn.execute(
            """
            INSERT INTO reconciliation_records
            (sale_id, admin_id, old_status, new_status, final_adjustment)
            VALUES (?, ?, ?, ?, ?)
            """,
            (sale_id, admin_id, old_status, new_status, final_adjustment),
        )

    def list_by_user(self, user_id: str) -> List[PayoutTransaction]:
        """List user transactions."""
        rows = self.conn.execute(
            "SELECT * FROM payout_transactions WHERE user_id = ? ORDER BY id",
            (user_id,),
        ).fetchall()
        return [self._row_to_txn(r) for r in rows]
