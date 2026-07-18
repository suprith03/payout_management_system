"""Test suite for payout system."""

import pytest
from datetime import datetime, timedelta
from pathlib import Path

import sys
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.database import init_db, get_connection
from src.repositories.user_repository import UserRepository
from src.repositories.sale_repository import SaleRepository
from src.repositories.balance_repository import BalanceRepository
from src.services.advance_payout_service import AdvancePayoutService
from src.services.reconciliation_service import ReconciliationService
from src.services.withdrawal_service import WithdrawalService
from src.services.payout_recovery_service import PayoutRecoveryService


@pytest.fixture
def db_path(tmp_path):
    """Fresh test database."""
    path = tmp_path / "test.db"
    init_db(path)
    return path


@pytest.fixture
def conn(db_path):
    """Database connection fixture."""
    with get_connection(db_path) as connection:
        UserRepository(connection).ensure_user("john_doe")
        yield connection


class TestAdvancePayout:
    """Advance payout tests."""

    def test_advance_10_percent(self, conn):
        """Verify 10% advance."""
        sales = SaleRepository(conn)
        sale = sales.create_sale("john_doe", "brand_1", 40.0)
        result = AdvancePayoutService(conn).run_advance_job("john_doe")
        assert result["total_amount"] == 4.0
        updated = sales.get_by_id(sale.id)
        assert updated.advance_paid == 4.0

    def test_no_duplicate_advance(self, conn):
        """Prevent double advance."""
        SaleRepository(conn).create_sale("john_doe", "brand_1", 40.0)
        service = AdvancePayoutService(conn)
        first = service.run_advance_job("john_doe")
        second = service.run_advance_job("john_doe")
        assert first["processed_count"] == 1
        assert second["processed_count"] == 0

    def test_example_scenario(self, conn):
        """Full example from prompt."""
        sales_repo = SaleRepository(conn)
        ids = [sales_repo.create_sale("john_doe", "brand_1", 40.0).id for _ in range(3)]

        advance = AdvancePayoutService(conn).run_advance_job("john_doe")
        assert advance["total_amount"] == 12.0

        recon = ReconciliationService(conn).reconcile_batch([
            {"sale_id": ids[0], "status": "rejected"},
            {"sale_id": ids[1], "status": "approved"},
            {"sale_id": ids[2], "status": "approved"},
        ], "admin")
        assert recon["total_final_payout"] == 68.0

        balance = BalanceRepository(conn).get_balance("john_doe")
        assert balance.withdrawable_balance == 80.0


class TestReconciliation:
    """Reconciliation calculation tests."""

    def test_approved_remaining(self, conn):
        """Approved sale payout."""
        sales = SaleRepository(conn)
        sale = sales.create_sale("john_doe", "brand_1", 30.0)
        AdvancePayoutService(conn).run_advance_job("john_doe")
        result = ReconciliationService(conn).reconcile_sale(sale.id, "approved", "admin")
        assert result["final_adjustment"] == 27.0

    def test_rejected_clawback(self, conn):
        """Rejected sale clawback."""
        sales = SaleRepository(conn)
        sale = sales.create_sale("john_doe", "brand_1", 50.0)
        AdvancePayoutService(conn).run_advance_job("john_doe")
        result = ReconciliationService(conn).reconcile_sale(sale.id, "rejected", "admin")
        assert result["final_adjustment"] == -5.0

    def test_cannot_reconcile_twice(self, conn):
        """Block double reconciliation."""
        sales = SaleRepository(conn)
        sale = sales.create_sale("john_doe", "brand_1", 40.0)
        service = ReconciliationService(conn)
        service.reconcile_sale(sale.id, "approved", "admin")
        with pytest.raises(ValueError, match="already reconciled"):
            service.reconcile_sale(sale.id, "rejected", "admin")


class TestWithdrawal:
    """Withdrawal restriction tests."""

    def test_24_hour_cooldown(self, conn):
        """Enforce withdrawal cooldown."""
        SaleRepository(conn).create_sale("john_doe", "brand_1", 100.0)
        AdvancePayoutService(conn).run_advance_job("john_doe")
        service = WithdrawalService(conn)
        now = datetime(2026, 1, 1, 12, 0, 0)
        service.request_withdrawal("john_doe", 5.0, now=now)
        with pytest.raises(ValueError, match="24 hours"):
            service.request_withdrawal("john_doe", 1.0, now=now + timedelta(hours=1))

    def test_withdrawal_after_cooldown(self, conn):
        """Allow withdrawal after cooldown."""
        SaleRepository(conn).create_sale("john_doe", "brand_1", 100.0)
        AdvancePayoutService(conn).run_advance_job("john_doe")
        service = WithdrawalService(conn)
        now = datetime(2026, 1, 1, 12, 0, 0)
        service.request_withdrawal("john_doe", 5.0, now=now)
        result = service.request_withdrawal("john_doe", 1.0, now=now + timedelta(hours=25))
        assert result["amount"] == 1.0


class TestPayoutRecovery:
    """Failed payout recovery tests."""

    def test_credit_back_on_failure(self, conn):
        """Restore balance on failure."""
        SaleRepository(conn).create_sale("john_doe", "brand_1", 100.0)
        AdvancePayoutService(conn).run_advance_job("john_doe")
        withdrawal = WithdrawalService(conn)
        result = withdrawal.request_withdrawal("john_doe", 5.0)
        txn_id = result["transaction_id"]
        balance_before = BalanceRepository(conn).get_balance("john_doe").withdrawable_balance

        recovery = PayoutRecoveryService(conn).handle_failed_payout(
            txn_id, "failed", "Bank rejected transfer"
        )
        assert recovery["credited_amount"] == 5.0
        balance_after = BalanceRepository(conn).get_balance("john_doe").withdrawable_balance
        assert balance_after == balance_before + 5.0

    def test_user_can_withdraw_again(self, conn):
        """Retry after failure."""
        SaleRepository(conn).create_sale("john_doe", "brand_1", 200.0)
        AdvancePayoutService(conn).run_advance_job("john_doe")
        withdrawal = WithdrawalService(conn)
        now = datetime(2026, 6, 1, 10, 0, 0)
        txn = withdrawal.request_withdrawal("john_doe", 10.0, now=now)
        PayoutRecoveryService(conn).handle_failed_payout(txn["transaction_id"], "cancelled")
        retry = withdrawal.request_withdrawal("john_doe", 10.0, now=now + timedelta(hours=25))
        assert retry["amount"] == 10.0
