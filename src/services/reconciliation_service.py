"""Sale reconciliation logic."""

import sqlite3
from typing import Dict, List

from src.models.enums import SaleStatus, PayoutStatus, TransactionType
from src.repositories.balance_repository import BalanceRepository
from src.repositories.payout_repository import PayoutRepository
from src.repositories.sale_repository import SaleRepository


class ReconciliationService:
    """Admin reconciliation workflows."""

    def __init__(self, conn: sqlite3.Connection):
        self.sales = SaleRepository(conn)
        self.balances = BalanceRepository(conn)
        self.payouts = PayoutRepository(conn)

    def reconcile_sale(self, sale_id: int, new_status: str, admin_id: str) -> Dict:
        """Reconcile single sale."""
        sale = self.sales.get_by_id(sale_id)
        if not sale:
            raise ValueError(f"Sale {sale_id} not found")

        if sale.status != SaleStatus.PENDING:
            raise ValueError(f"Sale {sale_id} already reconciled as {sale.status.value}")

        target = SaleStatus(new_status)
        if target not in {SaleStatus.APPROVED, SaleStatus.REJECTED}:
            raise ValueError("Reconciliation status must be approved or rejected")

        adjustment = sale.final_adjustment(target)
        self.sales.update_status(sale_id, target)
        self.payouts.record_reconciliation(
            sale_id=sale_id,
            admin_id=admin_id,
            old_status=sale.status.value,
            new_status=target.value,
            final_adjustment=adjustment,
        )

        if adjustment != 0:
            self.payouts.create_transaction(
                user_id=sale.user_id,
                amount=abs(adjustment),
                txn_type=TransactionType.FINAL,
                status=PayoutStatus.COMPLETED,
                sale_id=sale_id,
                idempotency_key=f"final-sale-{sale_id}-{target.value}",
            )
            self.balances.credit(sale.user_id, adjustment)

        return {
            "sale_id": sale_id,
            "user_id": sale.user_id,
            "old_status": sale.status.value,
            "new_status": target.value,
            "earning": sale.earning,
            "advance_paid": sale.advance_paid,
            "final_adjustment": adjustment,
        }

    def reconcile_batch(self, updates: List[Dict], admin_id: str) -> Dict:
        """Reconcile multiple sales."""
        results = []
        errors = []
        for item in updates:
            try:
                result = self.reconcile_sale(item["sale_id"], item["status"], admin_id)
                results.append(result)
            except ValueError as exc:
                errors.append({"sale_id": item.get("sale_id"), "error": str(exc)})

        total_final = round(sum(r["final_adjustment"] for r in results), 2)
        return {
            "reconciled_count": len(results),
            "error_count": len(errors),
            "total_final_payout": total_final,
            "results": results,
            "errors": errors,
        }

    def calculate_final_payout_preview(self, user_id: str) -> Dict:
        """Preview final payout breakdown."""
        sales = self.sales.list_by_user(user_id)
        rows = []
        total = 0.0
        for sale in sales:
            if sale.status == SaleStatus.PENDING:
                approved_adj = sale.final_adjustment(SaleStatus.APPROVED)
                rejected_adj = sale.final_adjustment(SaleStatus.REJECTED)
                rows.append({
                    "sale_id": sale.id,
                    "status": sale.status.value,
                    "earning": sale.earning,
                    "advance_paid": sale.advance_paid,
                    "if_approved": approved_adj,
                    "if_rejected": rejected_adj,
                })
            elif sale.status in {SaleStatus.APPROVED, SaleStatus.REJECTED}:
                adj = sale.final_adjustment(sale.status)
                rows.append({
                    "sale_id": sale.id,
                    "status": sale.status.value,
                    "earning": sale.earning,
                    "advance_paid": sale.advance_paid,
                    "final_adjustment": adj,
                })
                total += adj
        return {"user_id": user_id, "total_final_payout": round(total, 2), "breakdown": rows}
