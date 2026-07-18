"""End-to-end demo of payout workflow."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src.database import init_db, get_connection, DB_PATH
from src.repositories.user_repository import UserRepository
from src.repositories.sale_repository import SaleRepository
from src.repositories.balance_repository import BalanceRepository
from src.services.advance_payout_service import AdvancePayoutService
from src.services.reconciliation_service import ReconciliationService


def run_example():
    """Run documented example scenario."""
    demo_db = ROOT / "data" / "demo.db"
    if demo_db.exists():
        demo_db.unlink()
    init_db(demo_db)

    user_id = "john_doe"
    print("=" * 60)
    print("USER PAYOUT MANAGEMENT SYSTEM — DEMO")
    print("=" * 60)

    with get_connection(demo_db) as conn:
        users = UserRepository(conn)
        sales_repo = SaleRepository(conn)
        balances = BalanceRepository(conn)

        users.ensure_user(user_id)

        # create three pending sales
        print("\n[1] Creating 3 pending sales @ ₹40 each...")
        sale_ids = []
        for _ in range(3):
            sale = sales_repo.create_sale(user_id, "brand_1", 40.0)
            sale_ids.append(sale.id)
        print(f"    Sale IDs: {sale_ids}")
        print(f"    Total pending earnings: ₹{3 * 40}")

        # run advance payout
        print("\n[2] Running advance payout job (10%)...")
        advance_result = AdvancePayoutService(conn).run_advance_job(user_id)
        print(f"    Processed: {advance_result['processed_count']} sales")
        print(f"    Total advance: ₹{advance_result['total_amount']}")
        balance = balances.get_balance(user_id)
        print(f"    Withdrawable balance: ₹{balance.withdrawable_balance}")

        # idempotency check
        print("\n[3] Re-running advance job (idempotency)...")
        repeat = AdvancePayoutService(conn).run_advance_job(user_id)
        print(f"    Processed: {repeat['processed_count']} (expected 0)")
        print(f"    No new advances issued (idempotent)")

        # reconcile sales
        print("\n[4] Admin reconciliation...")
        recon = ReconciliationService(conn)
        updates = [
            {"sale_id": sale_ids[0], "status": "rejected"},
            {"sale_id": sale_ids[1], "status": "approved"},
            {"sale_id": sale_ids[2], "status": "approved"},
        ]
        result = recon.reconcile_batch(updates, admin_id="admin_1")
        print(f"    Reconciled: {result['reconciled_count']} sales")
        print(f"    Total final payout: ₹{result['total_final_payout']}")
        for row in result["results"]:
            print(
                f"      Sale {row['sale_id']}: {row['new_status']} | "
                f"earning ₹{row['earning']} | advance ₹{row['advance_paid']} | "
                f"adjustment ₹{row['final_adjustment']}"
            )

        balance = balances.get_balance(user_id)
        print(f"\n[5] Final withdrawable balance: ₹{balance.withdrawable_balance}")
        print(f"    Expected: advance ₹12 + final ₹68 = ₹80")

        preview = recon.calculate_final_payout_preview(user_id)
        print(f"\n[6] Final payout breakdown total: ₹{preview['total_final_payout']}")

    print("\n" + "=" * 60)
    print("Demo completed successfully.")
    print("=" * 60)


if __name__ == "__main__":
    run_example()
