"""Balance persistence operations."""

import sqlite3
from typing import Optional

from src.models.user_balance import UserBalance


class BalanceRepository:
    """Balance CRUD access."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def get_balance(self, user_id: str) -> UserBalance:
        """Fetch user balance."""
        row = self.conn.execute(
            "SELECT * FROM user_balances WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if not row:
            raise ValueError(f"Balance not found for user: {user_id}")
        return UserBalance(
            user_id=row["user_id"],
            withdrawable_balance=row["withdrawable_balance"],
            last_withdrawal_at=row["last_withdrawal_at"],
        )

    def credit(self, user_id: str, amount: float) -> float:
        """Add to balance."""
        self.conn.execute(
            """
            UPDATE user_balances
            SET withdrawable_balance = withdrawable_balance + ?,
                updated_at = datetime('now')
            WHERE user_id = ?
            """,
            (amount, user_id),
        )
        return self.get_balance(user_id).withdrawable_balance

    def debit(self, user_id: str, amount: float) -> float:
        """Subtract from balance."""
        balance = self.get_balance(user_id)
        if amount > balance.withdrawable_balance:
            raise ValueError("Insufficient balance")
        self.conn.execute(
            """
            UPDATE user_balances
            SET withdrawable_balance = withdrawable_balance - ?,
                updated_at = datetime('now')
            WHERE user_id = ?
            """,
            (amount, user_id),
        )
        return self.get_balance(user_id).withdrawable_balance

    def record_withdrawal_time(self, user_id: str, at: str | None = None) -> None:
        """Update last withdrawal."""
        if at:
            self.conn.execute(
                """
                UPDATE user_balances
                SET last_withdrawal_at = ?, updated_at = datetime('now')
                WHERE user_id = ?
                """,
                (at, user_id),
            )
        else:
            self.conn.execute(
                """
                UPDATE user_balances
                SET last_withdrawal_at = datetime('now'), updated_at = datetime('now')
                WHERE user_id = ?
                """,
                (user_id,),
            )
