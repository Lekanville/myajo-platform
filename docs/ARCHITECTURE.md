# MyAjo Architecture Decision Records (ADR)

**System:** MyAjo (Digital Rotating Savings and Credit Association / ROSCA Platform)  
**Status:** Approved & Implemented  
**Date:** 2026-12-01  
**Runtime:** Python 3.12, FastAPI, Async SQLAlchemy 2.0, PostgreSQL 16 Alpine, Docker Compose  

---

## 1. Domain Context & Architectural Overview

A **Rotating Savings and Credit Association (ROSCA)**—known traditionally as *Ajo*, *Esusu*, *Chit Fund*, or *Tontine*—is an informal financial mechanism where a cohort of individuals contribute a fixed monetary sum into a pooled common pot at regular intervals (weekly or monthly). In each cycle, one member of the cohort receives the entirety of the pooled pot according to a predefined rotation order.

Digitalizing a ROSCA introduces unique FinTech demands that exceed simple CRUD applications:
1. **Financial Precision:** Total pooled collections must match total disbursements down to the lowest currency unit with zero tolerance for floating-point drift.
2. **Deterministic Queue Scheduling:** Payout order determines liquidity timing. Slot allocation must be unique, immutable against races, and safely swappable when life emergencies arise.
3. **Communal Transparency vs. Privacy:** Members require proof that peers have contributed before disbursements occur, yet personal banking tokens and reference numbers must remain protected from non-privileged members.
4. **Asynchronous Throughput:** High concurrent operations under an async event loop must prevent race conditions and transaction deadlocks while maintaining relational integrity.

This document records the foundational architectural decisions and technical guarantees governing the MyAjo platform.

---

## ADR 001: Zero-Float Monetary Policy & Financial Precision

### Context & Problem Statement
In financial applications, using IEEE 754 floating-point numbers (`float` in Python or `Float` in SQL) introduces binary fraction approximations (e.g., `0.1 + 0.2 = 0.30000000000000004`). In a ROSCA where contributions are summed and distributed across dozens of rounds, floating-point rounding errors compound, creating fractional balance discrepancies, audit failures, and reconciliation issues.

### Decision
We enforce a strict **Zero-Float Policy** across all application tiers:
- **Database Layer (SQLAlchemy / PostgreSQL):** All monetary amounts (`contribution_amount`, `amount`) are modeled as `Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)`.
- **API & Validation Layer (Pydantic v2):** Input amounts are parsed and validated strictly using `Decimal`:
  ```python
  amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
  ```
- **Service Layer Arithmetic:** All calculations, balance summations, and comparison checks use Python's built-in `decimal.Decimal` with fixed 2-place precision.
- **Frontend Layer:** Monetary values are modeled as formatted strings or fixed-precision numeric values, never subjected to naive float manipulation.

### Consequences & Invariants
- **Database Invariant:** The database schema rejects any input exceeding 12 total digits or 2 decimal places.
- **Precision Guarantee:** `sum(contributions)` strictly equals `payout_amount` for all complete cycles.
- **Enforcement:** Code reviews and automated linting reject any introduction of Python `float` for monetary math.

---

## ADR 002: Slot Integrity, Unique Invariants & Atomic Negative-Sentinel Slot Swaps

### Context & Problem Statement
In a ROSCA group of $N$ slots, each slot represents the cycle round ($1 \dots N$) in which a member receives the pooled disbursement. This introduces two database invariants:
1. A user can join a specific group only once (`uq_group_user`).
2. Each payout position within a group must be uniquely assigned to one member (`uq_group_payout_order`).

When two members agree to swap payout rounds (e.g., Member A in slot 1 and Member B in slot 2), executing a naive update:
```sql
UPDATE memberships SET payout_order = 2 WHERE id = A;
UPDATE memberships SET payout_order = 1 WHERE id = B;
```
immediately fails on the first update because slot 2 is already occupied by Member B, triggering a `UniqueConstraint` (`uq_group_payout_order`) violation.

### Decision
We resolved this dilemma through an **In-Transaction Negative Sentinel Swapping Pattern**:
1. Both members are validated as active participants of the identical group.
2. The proposal is registered as a `SwapRequest` in `PENDING` state.
3. Upon acceptance by the recipient member, the exchange occurs inside an isolated atomic database transaction:
   - **Step A (Sentinel Staging):** The requester's `payout_order` is updated to a temporary negative sentinel value:
     ```python
     requester.payout_order = -abs(orig_req_order)
     await db.flush()
     ```
   - **Step B (Slot Migration):** The receiver's `payout_order` is assigned to the requester's original positive slot number:
     ```python
     receiver.payout_order = orig_req_order
     await db.flush()
     ```
   - **Step C (Sentinel Clearance):** The requester's `payout_order` is updated to the receiver's original slot number:
     ```python
     requester.payout_order = orig_rec_order
     await db.flush()
     ```
   - **Step D (Commit):** The transaction commits atomically.
4. If an unexpected error occurs during any step, `db.rollback()` restores both members to their original slots.

```
+-----------------------------------------------------------------------------------+
|                           ATOMIC SENTINEL SLOT SWAP                                |
+-----------------------------------------------------------------------------------+
|  Initial State:       Requester [Slot 1]              Receiver [Slot 3]           |
|                                                                                   |
|  Step A (Flush):      Requester [Slot -1] (Sentinel)  Receiver [Slot 3]           |
|                                                                                   |
|  Step B (Flush):      Requester [Slot -1]             Receiver [Slot 1]           |
|                                                                                   |
|  Step C (Flush):      Requester [Slot 3]              Receiver [Slot 1]           |
|                                                                                   |
|  Step D (Commit):     Requester [Slot 3]              Receiver [Slot 1] (Complete)|
+-----------------------------------------------------------------------------------+
```

### Consequences & Invariants
- **Zero Constraint Violation:** Because legitimate payout orders are positive integers ($1 \le k \le N$), the negative sentinel value $-k$ never collides with any existing slot.
- **Strict Atomicity:** The intermediate sentinel state is only visible within the active database transaction flush; other sessions never read a negative payout slot.
- **Race Condition Immunity:** Concurrent join attempts or swap requests are isolated by PostgreSQL transaction row-level locking.

---

## ADR 003: Asynchronous Database Operations & Eager Relationship Loading (`selectinload`)

### Context & Problem Statement
MyAjo uses FastAPI alongside async SQLAlchemy 2.0 with the `asyncpg` binary driver for non-blocking database I/O. In standard synchronous SQLAlchemy, accessing an unpopulated relationship attribute triggers an on-demand SQL query (implicit lazy loading). In an asynchronous runtime, implicit I/O from property access is forbidden and raises `sqlalchemy.exc.MissingGreenlet: greenlet_spawn has not been called`.

Furthermore, default session behavior marks attributes as expired after `commit()`, leading to subsequent `MissingGreenlet` errors when building response models after persistence.

### Decision
1. **Session Configuration:** The async session maker is configured with `expire_on_commit=False`:
   ```python
   async_session_maker = async_sessionmaker(
       bind=engine,
       class_=AsyncSession,
       expire_on_commit=False,
       autoflush=False,
       autocommit=False,
   )
   ```
2. **Explicit Eager Loading (`selectinload`):** Every database query that returns entities whose related models are serialized in Pydantic schemas MUST explicitly declare eager loading strategies using `selectinload`:
   - Group queries eagerly load members: `selectinload(Group.members)`
   - Membership queries eagerly load users: `selectinload(Membership.user)`
   - Swap queries eagerly load requester, receiver, and group:
     ```python
     select(SwapRequest).options(
         selectinload(SwapRequest.requester).selectinload(Membership.user),
         selectinload(SwapRequest.receiver).selectinload(Membership.user),
         selectinload(SwapRequest.group),
     )
     ```

### Consequences & Invariants
- **No `MissingGreenlet` Exceptions:** Relationship attributes remain in memory post-commit and serialize cleanly to Pydantic models.
- **Predictable Query Counts:** Replaces unpredictable $N+1$ lazy load queries with deterministic, parallelized `SELECT ... WHERE id IN (...)` queries generated by `selectinload`.

---

## ADR 004: Dual-Tier Group Ledger Transparency & Privacy Controls

### Context & Problem Statement
Traditional ROSCA circles succeed because social pressure and visibility keep members honest: everyone knows who has paid and who is defaulting. If a digital platform hides payment records entirely, confidence collapses. However, exposing complete raw transaction metadata (such as personal banking reference codes, transfer session tokens, or account notes) creates privacy and fraud vectors.

### Decision
We implement a **Dual-Tier Group Transparency Ledger**:
1. **Public Group Ledger:** Any authenticated member of a group can query the contribution ledger (`GET /api/v1/groups/{group_id}/contributions`) and payout history (`GET /api/v1/groups/{group_id}/payouts`).
2. **Selective Reference Masking:**
   - When a group `ADMIN` views contributions, they receive the full unmasked `payment_reference` string to reconcile external bank statements.
   - When a regular `MEMBER` views contributions, the service layer masks the reference, retaining only the terminal 4 characters (e.g., `***9812`).
3. **P2P Swap Visibility:** All proposed and completed slot swaps are visible to the entire group (`GET /api/v1/groups/{group_id}/swaps`) to prevent backroom queue alterations and maintain collective consensus.
4. **Disbursement Prerequisite Invariant:** Payout disbursement for cycle $C$ requires that 100% of active members possess a `VERIFIED` contribution record for cycle $C$. The admin cannot trigger payout disbursement if any member's contribution is pending or missing.

### Consequences & Invariants
- **Auditable Accountability:** Members verify that funds are collected before disbursements occur.
- **Information Protection:** PII and banking identifiers are shielded without compromising auditability.

---

## ADR 005: Governed Human-in-the-Loop Database Migration Lifecycle

### Context & Problem Statement
Automated database schema changes executed directly in production environments or uncontrolled CI pipelines risk severe data corruption, unexpected column drops, and downtime from table locks. In a financial system handling immutable ledgers, schema evolution must be deterministic and auditable.

### Decision
We enforce a **Governed Migration Lifecycle**:
1. **Single Source of Truth:** SQLAlchemy models defined under `backend/app/models/` represent the target schema state.
2. **Container-Isolated Generation:** Migration scripts are generated inside the running backend container against the active PostgreSQL database instance:
   ```bash
   docker compose exec backend alembic revision --autogenerate -m "descriptive_migration_name"
   ```
3. **Mandatory Human Review:** The generated Python file in `alembic/versions/` must be committed to source control and undergo developer peer review. Auto-generated migration scripts are inspected for:
   - Accidental table drops or column type downgrades.
   - Index creation and foreign key naming constraints.
   - Decimal / Numeric precision definitions.
4. **Governed Execution:** `alembic upgrade head` is executed either explicitly by the developer or systematically via `entrypoint.sh` only upon validated deployment.

### Consequences & Invariants
- **Zero Unreviewed Migrations:** Schema changes cannot be applied without checked-in migration scripts.
- **Reproducible Environments:** Local, testing, staging, and production databases transition through identical migration chains.

---

## Summary of Core Architectural Invariants

| Invariant | Implementation Mechanism | Validation Layer | Failure Consequence |
| :--- | :--- | :--- | :--- |
| **Zero Float Arithmetic** | `Numeric(12, 2)` & `Decimal` | Pydantic `Field(max_digits=12, decimal_places=2)` | 422 Unprocessable Entity / DB rejection |
| **Unique Slot Assignment** | `UniqueConstraint("group_id", "payout_order")` | Service check + Database constraint | 409 Conflict |
| **Unique User Membership** | `UniqueConstraint("group_id", "user_id")` | Service check + Database constraint | 409 Conflict |
| **Safe Atomic Slot Swap** | Negative Sentinel (`-abs(slot)`) flush | Three-stage transaction in `swap_service.py` | Transaction rollback |
| **Full Disbursal Condition** | Verified contribution count == total active members | `payout_service.trigger_payout` | 400 Bad Request |
| **Ledger Privacy** | `_mask_payment_reference` for non-admins | Service layer role check | References sanitized |
| **Async Relationship Access**| `selectinload` & `expire_on_commit=False` | Database session configuration | Prevents `MissingGreenlet` |
