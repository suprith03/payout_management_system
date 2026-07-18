"""Sale persistence operations."""

import sqlite3
from typing import List, Optional

from src.models.enums import SaleStatus
from src.models.sale import Sale


class SaleRepository:
    """Sale CRUD access."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def _row_to_sale(self, row: sqlite3.Row) -> Sale:
        """Map DB row to entity."""
        return Sale(
            id=row["id"],
            user_id=row["user_id"],
            brand=row["brand"],
            status=SaleStatus(row["status"]),
            earning=row["earning"],
            advance_paid=row["advance_paid"],
            advance_paid_at=row["advance_paid_at"],
            reconciled_at=row["reconciled_at"],
        )

    def create_sale(self, user_id: str, brand: str, earning: float) -> Sale:
        """Insert pending sale."""
        cursor = self.conn.execute(
            """
            INSERT INTO sales (user_id, brand, status, earning)
            VALUES (?, ?, 'pending', ?)
            """,
            (user_id, brand, earning),
        )
        return self.get_by_id(cursor.lastrowid)

    def get_by_id(self, sale_id: int) -> Optional[Sale]:
        """Fetch sale by ID."""
        row = self.conn.execute(
            "SELECT * FROM sales WHERE id = ?", (sale_id,)
        ).fetchone()
        return self._row_to_sale(row) if row else None

    def get_pending_without_advance(self, user_id: str | None = None) -> List[Sale]:
        """List advance-eligible sales."""
        query = """
            SELECT * FROM sales
            WHERE status = 'pending' AND advance_paid = 0
        """
        params: tuple = ()
        if user_id:
            query += " AND user_id = ?"
            params = (user_id,)
        rows = self.conn.execute(query, params).fetchall()
        return [self._row_to_sale(r) for r in rows]

    def mark_advance_paid(self, sale_id: int, amount: float) -> None:
        """Record advance transfer."""
        self.conn.execute(
            """
            UPDATE sales
            SET advance_paid = ?, advance_paid_at = datetime('now'),
                updated_at = datetime('now')
            WHERE id = ? AND advance_paid = 0
            """,
            (amount, sale_id),
        )

    def update_status(self, sale_id: int, status: SaleStatus) -> None:
        """Update sale status."""
        self.conn.execute(
            """
            UPDATE sales
            SET status = ?, reconciled_at = datetime('now'), updated_at = datetime('now')
            WHERE id = ?
            """,
            (status.value, sale_id),
        )

    def list_by_user(self, user_id: str) -> List[Sale]:
        """List user sales."""
        rows = self.conn.execute(
            "SELECT * FROM sales WHERE user_id = ? ORDER BY id",
            (user_id,),
        ).fetchall()
        return [self._row_to_sale(r) for r in rows]
