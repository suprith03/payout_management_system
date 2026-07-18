"""User persistence operations."""

import sqlite3

from src.models.sale import Sale


class UserRepository:
    """User CRUD access."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def ensure_user(self, user_id: str) -> None:
        """Create user if missing."""
        self.conn.execute(
            "INSERT OR IGNORE INTO users (user_id) VALUES (?)",
            (user_id,),
        )
        self.conn.execute(
            "INSERT OR IGNORE INTO user_balances (user_id) VALUES (?)",
            (user_id,),
        )
