# Low-Level Design: User Payout Management System

## 1. Overview

This document describes the low-level design for an affiliate payout system that:

1. Pays **10% advance** on pending sales (once per sale)
2. Computes **final payout** after admin reconciliation (approved/rejected)
3. Enforces **one withdrawal per 24 hours**
4. **Recovers failed payouts** by crediting withdrawable balance

---

## 2. Requirements Mapping

| Business Rule | Implementation |
|---------------|----------------|
| 10% advance on pending sales | `AdvancePayoutService.run_advance_job()` |
| No duplicate advance per sale | `advance_payout_ledger.sale_id UNIQUE` + conditional update |
| Approved: final = earning − advance | `Sale.final_adjustment(APPROVED)` |
| Rejected: final = −advance | `Sale.final_adjustment(REJECTED)` |
| One withdrawal / 24h | `UserBalance.can_withdraw()` + `last_withdrawal_at` |
| Failed payout recovery | `PayoutRecoveryService.handle_failed_payout()` |

---

## 3. System Architecture

```
┌─────────────┐     ┌──────────────┐     ┌─────────────────┐
│  REST API   │────▶│   Services   │────▶│  Repositories   │
│  (Flask)    │     │  (Business)  │     │  (SQLite DAL)   │
└─────────────┘     └──────────────┘     └─────────────────┘
       │                    │                      │
       │                    ▼                      ▼
       │             ┌──────────────┐     ┌─────────────────┐
       └────────────▶│    Models    │     │    Database     │
                     │  (Entities)  │     │    (SQLite)     │
                     └──────────────┘     └─────────────────┘
```

### Layer Responsibilities

| Layer | Responsibility |
|-------|----------------|
| **API** | HTTP validation, request/response mapping |
| **Services** | Business rules, orchestration, transactions |
| **Repositories** | CRUD, SQL queries, persistence |
| **Models** | Domain entities, calculations, invariants |

---

## 4. Database Schema

### Entity Relationship Diagram

```
users (1) ──────< (N) sales
  │
  ├────── (1:1) user_balances
  │
  └──────< (N) payout_transactions

sales (1) ────── (0:1) advance_payout_ledger
sales (1) ──────< (N) reconciliation_records
```

### Tables

#### `users`
| Column | Type | Notes |
|--------|------|-------|
| id | INTEGER PK | Auto increment |
| user_id | TEXT UNIQUE | External identifier (e.g. john_doe) |
| created_at | TEXT | ISO timestamp |

#### `sales`
| Column | Type | Notes |
|--------|------|-------|
| id | INTEGER PK | |
| user_id | TEXT FK | → users.user_id |
| brand | TEXT | brand_1, brand_2, brand_3 |
| status | TEXT | pending \| approved \| rejected |
| earning | REAL | Sale commission amount |
| advance_paid | REAL | Amount already advanced (default 0) |
| advance_paid_at | TEXT | When advance was transferred |
| reconciled_at | TEXT | When admin reconciled |

**Indexes:** `(user_id, status)`, partial index on `status = 'pending'`

#### `user_balances`
| Column | Type | Notes |
|--------|------|-------|
| user_id | TEXT PK FK | |
| withdrawable_balance | REAL | Current available balance |
| last_withdrawal_at | TEXT | For 24h cooldown enforcement |

#### `advance_payout_ledger`
| Column | Type | Notes |
|--------|------|-------|
| id | INTEGER PK | |
| sale_id | INTEGER UNIQUE FK | **Ensures one advance per sale** |
| user_id | TEXT FK | |
| amount | REAL | Advance transferred |
| status | TEXT | completed \| failed |
| transferred_at | TEXT | |

#### `payout_transactions`
| Column | Type | Notes |
|--------|------|-------|
| id | INTEGER PK | |
| user_id | TEXT FK | |
| amount | REAL | Always positive |
| txn_type | TEXT | advance \| final \| withdrawal |
| status | TEXT | initiated → completed/failed/cancelled/rejected |
| sale_id | INTEGER FK | Nullable (withdrawals) |
| idempotency_key | TEXT UNIQUE | Prevents duplicate API calls |
| failure_reason | TEXT | |

#### `reconciliation_records`
| Column | Type | Notes |
|--------|------|-------|
| id | INTEGER PK | |
| sale_id | INTEGER FK | |
| admin_id | TEXT | Who performed reconciliation |
| old_status | TEXT | Always `pending` |
| new_status | TEXT | approved \| rejected |
| final_adjustment | REAL | Credited to user balance |

---

## 5. Class Design

```
┌──────────────────────────────────────────────────────────────┐
│                         Sale                                  │
├──────────────────────────────────────────────────────────────┤
│ + id, user_id, brand, status, earning, advance_paid        │
├──────────────────────────────────────────────────────────────┤
│ + advance_eligible: bool                                     │
│ + advance_amount: float          // earning × 10%            │
│ + final_adjustment(status): float                            │
└──────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│                      UserBalance                              │
├──────────────────────────────────────────────────────────────┤
│ + user_id, withdrawable_balance, last_withdrawal_at          │
├──────────────────────────────────────────────────────────────┤
│ + can_withdraw(amount, now): (bool, reason)                  │
└──────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│                   AdvancePayoutService                        │
├──────────────────────────────────────────────────────────────┤
│ + run_advance_job(user_id?): Dict                            │
│   • Find pending sales with advance_paid = 0                 │
│   • Transfer 10%, update ledger, credit balance              │
└──────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│                  ReconciliationService                        │
├──────────────────────────────────────────────────────────────┤
│ + reconcile_sale(sale_id, status, admin_id): Dict            │
│ + reconcile_batch(updates, admin_id): Dict                   │
│ + calculate_final_payout_preview(user_id): Dict              │
└──────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│                    WithdrawalService                          │
├──────────────────────────────────────────────────────────────┤
│ + request_withdrawal(user_id, amount, key?, now?): Dict      │
│ + complete_withdrawal(transaction_id): Dict                  │
└──────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│                   PayoutRecoveryService                       │
├──────────────────────────────────────────────────────────────┤
│ + handle_failed_payout(txn_id, status, reason?): Dict        │
│   • Credit amount back to withdrawable balance               │
└──────────────────────────────────────────────────────────────┘
```

---

## 6. Workflows

### 6.1 Advance Payout Job

```mermaid
sequenceDiagram
    participant Job as Advance Job
    participant DB as Database
    participant User as User Balance

    Job->>DB: SELECT pending sales WHERE advance_paid = 0
    loop Each eligible sale
        Job->>DB: UPDATE sale SET advance_paid = 10%
        Job->>DB: INSERT advance_payout_ledger (UNIQUE sale_id)
        Job->>DB: INSERT payout_transaction (type=advance)
        Job->>User: CREDIT balance += advance_amount
    end
```

**Idempotency:** Re-running the job skips sales where `advance_paid > 0` or ledger entry exists.

### 6.2 Reconciliation Flow

```mermaid
sequenceDiagram
    participant Admin
    participant Svc as ReconciliationService
    participant DB as Database

    Admin->>Svc: reconcile_sale(id, approved/rejected)
    Svc->>DB: Verify status = pending
    Svc->>Svc: Calculate final_adjustment
    alt Approved
        Svc->>Svc: adjustment = earning - advance_paid
    else Rejected
        Svc->>Svc: adjustment = -advance_paid
    end
    Svc->>DB: UPDATE sale status
    Svc->>DB: INSERT reconciliation_record
    Svc->>DB: CREDIT balance += adjustment
```

### 6.3 Withdrawal + Failure Recovery

```mermaid
sequenceDiagram
    participant User
    participant WS as WithdrawalService
    participant RS as RecoveryService
    participant DB as Database

    User->>WS: withdraw(amount)
    WS->>DB: Check 24h cooldown & balance
    WS->>DB: DEBIT balance, create txn (initiated)
    
    alt Payout succeeds
        WS->>DB: UPDATE txn status = completed
    else Payout fails
        RS->>DB: UPDATE txn status = failed/cancelled/rejected
        RS->>DB: CREDIT balance += amount
        User->>WS: Can withdraw again (after cooldown)
    end
```

---

## 7. API Specification

### Sales

**POST `/users/{userId}/sales`**
```json
{ "brand": "brand_1", "earning": 40 }
```

**GET `/users/{userId}/sales`** — List all sales with status and advance_paid.

### Advance Payout

**POST `/jobs/advance-payout`**
```json
{ "user_id": "john_doe" }  // optional; omit for all users
```

Response:
```json
{
  "processed_count": 3,
  "total_amount": 12.0,
  "processed": [{ "sale_id": 1, "amount": 4.0 }]
}
```

### Reconciliation

**POST `/admin/reconcile`**
```json
{
  "admin_id": "admin_1",
  "updates": [
    { "sale_id": 1, "status": "rejected" },
    { "sale_id": 2, "status": "approved" }
  ]
}
```

### Withdrawal

**POST `/users/{userId}/withdraw`**
```json
{ "amount": 10, "idempotency_key": "wd-001" }
```

### Failed Payout Recovery

**POST `/payouts/{transactionId}/fail`**
```json
{ "status": "failed", "failure_reason": "Bank rejected" }
```

---

## 8. Payout Calculation Reference

### Example (from prompt)

| Sale | Earning | Advance (10%) | Status | Final Adjustment |
|------|---------|---------------|--------|------------------|
| 1 | ₹40 | ₹4 | Rejected | −₹4 |
| 2 | ₹40 | ₹4 | Approved | ₹36 |
| 3 | ₹40 | ₹4 | Approved | ₹36 |

**Total Final Payout:** −4 + 36 + 36 = **₹68**  
**Total User Received:** Advance ₹12 + Final ₹68 = **₹80** (2 approved × ₹40)

### Formulas

```
advance_amount     = round(earning × 0.10, 2)

if approved:
    final_adjustment = earning - advance_paid
if rejected:
    final_adjustment = -advance_paid

withdrawable_balance += advance_amount        (on advance)
withdrawable_balance += final_adjustment      (on reconciliation)
withdrawable_balance -= withdrawal_amount     (on withdraw)
withdrawable_balance += failed_amount         (on payout failure)
```

---

## 9. Edge Cases & Failure Scenarios

| Scenario | Handling |
|----------|----------|
| Advance job runs twice | `advance_paid = 0` guard + UNIQUE `sale_id` in ledger |
| Reconcile already reconciled sale | Error: "already reconciled" |
| Withdraw with insufficient balance | Error before debit |
| Second withdrawal within 24h | Error with remaining cooldown |
| Duplicate withdrawal API call | Return existing txn via `idempotency_key` |
| Payout gateway failure | Recovery service credits balance back |
| Negative balance after rejected sales | Allowed (user owes clawback); blocks future withdrawals |
| Concurrent advance on same sale | Conditional `UPDATE WHERE advance_paid = 0` |
| Zero earning sale | Advance = 0, skipped |

---

## 10. Design Decisions & Trade-offs

### SQLite vs PostgreSQL
- **Chosen:** SQLite for portability and zero-config demo
- **Production:** PostgreSQL with `SELECT ... FOR UPDATE` on balance rows for concurrency

### Balance as computed vs stored
- **Chosen:** Stored `withdrawable_balance` for fast reads
- **Trade-off:** Must keep in sync via transactional updates; alternative is event-sourced ledger (more audit-friendly, slower reads)

### Advance credited to balance vs external transfer
- **Chosen:** Credit to internal balance immediately; withdrawal moves money out
- **Trade-off:** Simplifies demo; production would integrate payment gateway webhooks

### Idempotency keys
- **Chosen:** Client-provided keys on withdrawals; server-generated keys on advances (`advance-sale-{id}`)
- **Trade-off:** Requires client discipline for withdrawals; prevents duplicate charges

### 24-hour cooldown scope
- **Chosen:** Per-user, any withdrawal amount
- **Alternative:** Cooldown only above threshold; configurable per user tier

### Batch reconciliation
- **Chosen:** Single API with partial success (errors collected per sale)
- **Trade-off:** Some sales may reconcile while others fail; admin must review errors

---

## 11. Production Enhancements

1. **Message queue** for advance job (SQS/RabbitMQ) with at-least-once delivery + idempotency
2. **Payment gateway integration** (Razorpay/Cashfree) with webhook handlers
3. **Distributed locks** (Redis) for balance updates under high concurrency
4. **Audit log** immutable append-only store for compliance
5. **Admin dashboard** with reconciliation UI and dispute workflow
6. **Metrics** — advance job latency, failed payout rate, average reconciliation time
7. **Rate limiting** on withdrawal API
8. **Multi-currency support** with exchange rate table

---

## 12. Test Coverage

| Test | Validates |
|------|-----------|
| `test_advance_10_percent` | 10% calculation |
| `test_no_duplicate_advance` | Idempotent advance job |
| `test_example_scenario` | Full prompt example (₹68 final, ₹80 balance) |
| `test_approved_remaining` | Case 1: ₹30 − ₹3 = ₹27 |
| `test_rejected_clawback` | Case 2: −₹5 adjustment |
| `test_24_hour_cooldown` | Withdrawal restriction |
| `test_credit_back_on_failure` | Failed payout recovery |

Run: `pytest tests/ -v`
