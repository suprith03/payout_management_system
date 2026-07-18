"""Flask REST API endpoints."""

from flask import Flask, jsonify, request

from src.database import init_db, get_connection
from src.repositories.user_repository import UserRepository
from src.repositories.sale_repository import SaleRepository
from src.repositories.balance_repository import BalanceRepository
from src.repositories.payout_repository import PayoutRepository
from src.services.advance_payout_service import AdvancePayoutService
from src.services.reconciliation_service import ReconciliationService
from src.services.withdrawal_service import WithdrawalService
from src.services.payout_recovery_service import PayoutRecoveryService


def create_app(db_path=None) -> Flask:
    """Build Flask application."""
    app = Flask(__name__)
    app.config["DB_PATH"] = db_path
    init_db(db_path)

    def _conn():
        """Get DB connection."""
        return get_connection(app.config.get("DB_PATH"))

    @app.errorhandler(ValueError)
    def handle_value_error(exc):
        """Return validation errors."""
        return jsonify({"error": str(exc)}), 400

    @app.get("/health")
    def health():
        """Health check endpoint."""
        return jsonify({"status": "ok"})

    @app.post("/users/<user_id>/sales")
    def create_sale(user_id: str):
        """Register new pending sale."""
        body = request.get_json(force=True)
        brand = body.get("brand")
        earning = body.get("earning")
        if not brand or earning is None:
            return jsonify({"error": "brand and earning required"}), 400

        with _conn() as conn:
            UserRepository(conn).ensure_user(user_id)
            sale = SaleRepository(conn).create_sale(user_id, brand, float(earning))
            return jsonify({
                "id": sale.id,
                "user_id": sale.user_id,
                "brand": sale.brand,
                "status": sale.status.value,
                "earning": sale.earning,
            }), 201

    @app.get("/users/<user_id>/sales")
    def list_sales(user_id: str):
        """List user sales."""
        with _conn() as conn:
            sales = SaleRepository(conn).list_by_user(user_id)
            return jsonify([{
                "id": s.id,
                "brand": s.brand,
                "status": s.status.value,
                "earning": s.earning,
                "advance_paid": s.advance_paid,
            } for s in sales])

    @app.get("/users/<user_id>/balance")
    def get_balance(user_id: str):
        """Get withdrawable balance."""
        with _conn() as conn:
            UserRepository(conn).ensure_user(user_id)
            balance = BalanceRepository(conn).get_balance(user_id)
            return jsonify({
                "user_id": balance.user_id,
                "withdrawable_balance": balance.withdrawable_balance,
                "last_withdrawal_at": balance.last_withdrawal_at,
            })

    @app.post("/jobs/advance-payout")
    def run_advance_job():
        """Run advance payout job."""
        body = request.get_json(silent=True) or {}
        user_id = body.get("user_id")
        with _conn() as conn:
            result = AdvancePayoutService(conn).run_advance_job(user_id)
            return jsonify(result)

    @app.post("/admin/reconcile")
    def reconcile_sales():
        """Reconcile sales batch."""
        body = request.get_json(force=True)
        admin_id = body.get("admin_id", "admin")
        updates = body.get("updates", [])
        if not updates:
            return jsonify({"error": "updates array required"}), 400

        with _conn() as conn:
            result = ReconciliationService(conn).reconcile_batch(updates, admin_id)
            return jsonify(result)

    @app.post("/admin/reconcile/<int:sale_id>")
    def reconcile_single(sale_id: int):
        """Reconcile one sale."""
        body = request.get_json(force=True)
        admin_id = body.get("admin_id", "admin")
        status = body.get("status")
        if not status:
            return jsonify({"error": "status required"}), 400

        with _conn() as conn:
            result = ReconciliationService(conn).reconcile_sale(sale_id, status, admin_id)
            return jsonify(result)

    @app.get("/users/<user_id>/final-payout-preview")
    def final_payout_preview(user_id: str):
        """Preview final payout."""
        with _conn() as conn:
            result = ReconciliationService(conn).calculate_final_payout_preview(user_id)
            return jsonify(result)

    @app.post("/users/<user_id>/withdraw")
    def withdraw(user_id: str):
        """Request withdrawal."""
        body = request.get_json(force=True)
        amount = body.get("amount")
        idempotency_key = body.get("idempotency_key")
        if amount is None:
            return jsonify({"error": "amount required"}), 400

        with _conn() as conn:
            UserRepository(conn).ensure_user(user_id)
            result = WithdrawalService(conn).request_withdrawal(
                user_id, float(amount), idempotency_key
            )
            return jsonify(result), 201

    @app.post("/payouts/<int:transaction_id>/complete")
    def complete_payout(transaction_id: int):
        """Mark payout completed."""
        with _conn() as conn:
            result = WithdrawalService(conn).complete_withdrawal(transaction_id)
            return jsonify(result)

    @app.post("/payouts/<int:transaction_id>/fail")
    def fail_payout(transaction_id: int):
        """Handle failed payout."""
        body = request.get_json(force=True)
        status = body.get("status")
        reason = body.get("failure_reason")
        if not status:
            return jsonify({"error": "status required (cancelled/rejected/failed)"}), 400

        with _conn() as conn:
            result = PayoutRecoveryService(conn).handle_failed_payout(
                transaction_id, status, reason
            )
            return jsonify(result)

    @app.get("/users/<user_id>/transactions")
    def list_transactions(user_id: str):
        """List payout transactions."""
        with _conn() as conn:
            txns = PayoutRepository(conn).list_by_user(user_id)
            return jsonify([{
                "id": t.id,
                "amount": t.amount,
                "type": t.txn_type.value,
                "status": t.status.value,
                "sale_id": t.sale_id,
            } for t in txns])

    return app
