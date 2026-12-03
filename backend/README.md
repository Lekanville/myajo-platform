# MyAjo Backend

The **MyAjo Backend** provides the core business logic, asynchronous persistence, financial ledgering, and API interfaces for the MyAjo digital ROSCA (Ajo / Esusu) platform. Built on Python 3.12 and FastAPI, it enforces institutional FinTech guarantees including zero-float monetary calculations, atomic slot swaps, and peer-to-peer transparency.

---

## 1. Technology Stack & Key Libraries

- **Language & Runtime:** Python 3.12
- **Web Framework:** [FastAPI](https://fastapi.tiangolo.com/) (Async ASGI)
- **Data Validation & Settings:** [Pydantic v2](https://docs.pydantic.dev/) and `pydantic-settings`
- **Database & ORM:** [SQLAlchemy 2.0](https://docs.sqlalchemy.org/) with async engine
- **Database Driver:** [asyncpg](https://github.com/MagicStack/asyncpg) (PostgreSQL binary protocol)
- **Migrations:** [Alembic](https://alembic.sqlalchemy.org/) (Async environment)
- **Security & Cryptography:** `pwdlib` with Argon2 password hashing; `PyJWT` for HS256 tokens

---

## 2. Architecture & Directory Structure

```
backend/
├── app/
│   ├── main.py                  # FastAPI application entrypoint, middleware, and tags
│   ├── config.py                # Legacy config alias
│   ├── api/
│   │   ├── deps.py              # Shared dependencies (e.g. get_current_user)
│   │   └── v1/
│   │       ├── router.py        # API v1 aggregator router
│   │       └── endpoints/
│   │           ├── auth.py      # Registration, login, /me profile
│   │           └── groups.py    # Groups, memberships, contributions, payouts, swaps
│   ├── core/
│   │   ├── config.py            # Pydantic Settings (.env auto-resolution)
│   │   └── security.py          # Password hashing (Argon2) and JWT token helpers
│   ├── db/
│   │   └── session.py           # Async engine, sessionmaker, and get_db() dependency
│   ├── models/                  # SQLAlchemy 2.0 mapped models
│   │   ├── base.py              # Shared Declarative Base and UUID PK mixin
│   │   ├── user.py              # User entity (split name fields)
│   │   ├── group.py             # Group entity & frequency/status enums
│   │   ├── membership.py        # Membership entity & role enum
│   │   ├── transaction.py       # Contribution & Payout entities
│   │   ├── swap.py              # SwapRequest entity & SwapStatus enum
│   │   └── __init__.py          # Clean entity re-exports
│   ├── schemas/                 # Pydantic v2 validation and serialization schemas
│   │   ├── user.py              # UserBase, UserCreate, UserRead
│   │   ├── token.py             # Token, TokenPayload
│   │   ├── group.py             # GroupBase, GroupCreate, GroupRead
│   │   ├── membership.py        # MembershipBase, MembershipJoin, MembershipRead
│   │   ├── transaction.py       # Contribution & Payout schemas
│   │   ├── swap.py              # SwapRequestCreate, SwapRespond, SwapRequestRead
│   │   └── __init__.py          # Clean schema re-exports
│   └── services/                # Encapsulated ROSCA domain business logic
│       ├── contribution_service.py # Contribution validation & transparency ledger
│       ├── payout_service.py       # 100% verified checks & payout disbursement
│       └── swap_service.py         # In-transaction negative sentinel slot swapping
├── Dockerfile                   # Python 3.12-slim multi-stage image definition
├── entrypoint.sh                # Container entrypoint applying alembic upgrade head
└── requirements.txt             # Pinned production dependencies
```

---

## 3. Service Layer Deep-Dive

All transactional business rules are encapsulated within `backend/app/services/` to prevent route handlers from becoming monolithic and to guarantee transactional isolation:

### `contribution_service.py`
- **Strict Decimal Arithmetic:** Validates submitted monetary amounts against the group's fixed `contribution_amount` using `Decimal` comparisons to prevent partial or excessive payments.
- **Cycle Range Validation:** Enforces that $1 \le \text{cycle\_number} \le \text{total\_slots}$.
- **Duplicate Prevention:** Disallows submitting duplicate active/verified contributions for the same member in the same cycle.
- **Ledger Transparency & Masking:** Implements `_mask_payment_reference(ref)`. Non-admin members receive masked references (e.g. `***9812`), preventing external payment identifier scraping while preserving auditability. Admins receive full references for bank reconciliation.
- **Admin Verification:** Guarantees that only group admins can transition contributions from `PENDING` to `VERIFIED`.

### `payout_service.py`
- **Prerequisite Validation:** Enforces the critical ROSCA guarantee: a payout for cycle $C$ can **only** be triggered if 100% of active members possess a `VERIFIED` contribution record for cycle $C$.
- **Pot Calculation:** Disbursed amount strictly equals $\text{active\_members} \times \text{contribution\_amount}$.
- **Automatic Recipient Resolution:** Queries group membership to match `payout_order == cycle_number`.
- **Duplicate Payout Guard:** Rejects disbursement if a payout record already exists for the target cycle.

### `swap_service.py`
- **Peer Eligibility:** Validates that requester and receiver belong to the same group and are not identical.
- **Atomic Sentinel Swap Pattern:** To exchange slots without violating the database unique constraint `uq_group_payout_order`:
  1. Requester is temporarily updated to `-abs(orig_req_order)` and flushed.
  2. Receiver is assigned to `orig_req_order` and flushed.
  3. Requester is assigned to `orig_rec_order` and flushed.
  4. The transaction commits atomically.
- **Public Audit:** All proposed, approved, and rejected swap requests are visible to all members of the group.

---

## 4. Security & Ledger Controls

- **Argon2 Password Hashing:** Uses state-of-the-art Argon2 hashing via `pwdlib` to protect user passwords against GPU/ASIC cracking.
- **JWT Authentication:** Issues HS256-signed JSON Web Tokens carrying the user's UUID subject.
- **Role-Based Authorization:** Validates group admin rights (`MemberRole.ADMIN`) for verification and disbursement endpoints.
- **Separated User Names:** Users are modeled with explicit `first_name`, `last_name`, and optional `other_names` fields to support formal banking identification.

---

## 5. Governed Alembic Migration Workflow

Database schema modifications follow a strict human-in-the-loop workflow:

### Step 1: Update SQLAlchemy Models
Modify models under `backend/app/models/`. Never alter existing database tables manually.

### Step 2: Generate Migration in the Container
Run Alembic autogenerate inside the running backend container:
```bash
docker compose exec backend alembic revision --autogenerate -m "describe_schema_change"
```

### Step 3: Developer Code Review
Inspect the generated file in `alembic/versions/`. Verify that:
- Column types are accurate (`Numeric(12, 2)`, `UUID`, `Enum`).
- Constraints (`uq_group_payout_order`, `uq_group_user`) and indexes are properly registered.
- No unintended drops or table recreations are introduced.

### Step 4: Apply Migration
Once reviewed and approved, apply the migration:
```bash
docker compose exec backend alembic upgrade head
```

> **Rule:** Never execute `alembic upgrade head` unprompted without prior code review.

---

## 6. Testing & Database Verification

MyAjo includes automated test scripts to ensure financial invariants and relational loading remain intact:

### Run Full API Integration Tests
Tests user onboarding, group creation, member joins, duplicate slot rejection, cycle contributions, reference masking, admin verification, pooled payouts, and atomic slot swaps:
```bash
docker compose exec backend python tests/test_api.py
```

### Run Relational & Invariant DB Checks
Tests async session generation, `expire_on_commit=False`, `selectinload` relationship loading without `MissingGreenlet`, and enforcement of `uq_group_payout_order`:
```bash
docker compose exec backend python tests/verify_db.py
```

---

## 7. Local Development Without Docker (Optional)

If running directly on the host machine:
```bash
# 1. Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate

# 2. Install dependencies
pip install -r backend/requirements.txt

# 3. Configure environment
export DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/myajo
export PYTHONPATH=.

# 4. Run database migrations
alembic upgrade head

# 5. Start development server
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload
```

Interactive OpenAPI Swagger UI is available at `http://localhost:8000/docs`.  
ReDoc documentation is available at `http://localhost:8000/redoc`.
