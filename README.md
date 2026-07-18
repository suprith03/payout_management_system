# User Payout Management System

A Low-Level Design (LLD) implementation for managing affiliate sale payouts with advance payouts, admin reconciliation, withdrawal restrictions, and failed payout recovery.

## Features

| Feature | Description |
|---------|-------------|
| **Advance Payout** | 10% of pending sale earnings, transferred once per sale |
| **Reconciliation** | Admin approves/rejects sales; final payout adjusted for advance |
| **Withdrawal** | One withdrawal per 24 hours from withdrawable balance |
| **Failure Recovery** | Cancelled/rejected/failed payouts credited back to balance |

## Project Structure

```
payout-management-system/
├── docs/
│   └── LLD.md                 # Full low-level design document
├── src/
│   ├── database.py            # SQLite schema & connections
│   ├── models/                # Domain entities & enums
│   ├── repositories/          # Data access layer
│   ├── services/              # Business logic
│   └── api/routes.py          # REST API endpoints
├── tests/
│   └── test_payout_system.py  # Unit & integration tests
├── run_demo.py                # End-to-end example runner
└── requirements.txt
```

## Quick Start

```bash
cd payout-management-system
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Run demo (matches prompt example → final payout ₹68, balance ₹80)
python run_demo.py

# Run tests
pytest tests/ -v

# Start API server
python src/app.py
```

## Example Workflow

```
Pending Sales (3 × ₹40 = ₹120)
        ↓
Advance Job → ₹12 (10%)
        ↓
Reconciliation:
  • Rejected  → −₹4
  • Approved  → ₹36
  • Approved  → ₹36
        ↓
Final Payout = ₹68
Total Balance = ₹12 + ₹68 = ₹80
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/users/{userId}/sales` | Create pending sale |
| GET | `/users/{userId}/sales` | List user sales |
| GET | `/users/{userId}/balance` | Get withdrawable balance |
| POST | `/jobs/advance-payout` | Run advance payout job |
| POST | `/admin/reconcile` | Batch reconcile sales |
| POST | `/admin/reconcile/{saleId}` | Reconcile single sale |
| GET | `/users/{userId}/final-payout-preview` | Preview final payout |
| POST | `/users/{userId}/withdraw` | Request withdrawal |
| POST | `/payouts/{txnId}/complete` | Mark withdrawal complete |
| POST | `/payouts/{txnId}/fail` | Handle failed payout |
| GET | `/users/{userId}/transactions` | List transactions |

## Sample API Calls

```bash
# Create sale
curl -X POST http://localhost:5000/users/john_doe/sales \
  -H "Content-Type: application/json" \
  -d '{"brand":"brand_1","earning":40}'

# Run advance payout
curl -X POST http://localhost:5000/jobs/advance-payout \
  -H "Content-Type: application/json" \
  -d '{"user_id":"john_doe"}'

# Reconcile
curl -X POST http://localhost:5000/admin/reconcile \
  -H "Content-Type: application/json" \
  -d '{"admin_id":"admin_1","updates":[{"sale_id":1,"status":"approved"}]}'

# Withdraw
curl -X POST http://localhost:5000/users/john_doe/withdraw \
  -H "Content-Type: application/json" \
  -d '{"amount":10,"idempotency_key":"wd-001"}'
```

## Design Decisions

See [docs/LLD.md](docs/LLD.md) for full schema, class diagrams, edge cases, and trade-offs.

**Key choices:**
- **SQLite** for portable demo; production would use PostgreSQL with row-level locking
- **Idempotency keys** on advance and withdrawal prevent duplicate transfers
- **Separate ledger tables** (`advance_payout_ledger`, `payout_transactions`) for audit trail
- **Pessimistic balance checks** before debit to prevent overdraft

## Edge Cases Handled

- Duplicate advance job runs (unique constraint on `sale_id` in ledger)
- Double reconciliation blocked (status must be `pending`)
- Concurrent advance attempts (conditional update `WHERE advance_paid = 0`)
- 24-hour withdrawal cooldown enforced at service layer
- Failed payout recovery credits balance for re-withdrawal
- Idempotent withdrawal requests via `idempotency_key`

## License

MIT
