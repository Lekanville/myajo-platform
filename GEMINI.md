# MyAjo - FinTech & ROSCA Domain Rules

## Project Overview
**App Name:** MyAjo  
**Purpose:** A digital Rotating Savings and Credit Association (ROSCA / Ajo / Esusu) platform enabling group financial contributions, automated payout round tracking, and peer-to-peer slot swapping.

---

## FinTech Domain Rules & Guarantees

### 1. Strict Financial Precision
* **Zero Float Policy:** Monetary amounts MUST NEVER use floating-point types (`float` in Python or `Float` in databases) due to rounding inaccuracies.
* **SQLAlchemy Models:** Financial columns (`contribution_amount`, `amount`) MUST use `Mapped[Decimal] = mapped_column(Numeric(12, 2))`.
* **Pydantic Schemas:** Financial fields MUST enforce strict constraints:
  ```python
  amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
  ```
  This enforces positive currency values, up to 12 total digits, and exactly 2 decimal places.

### 2. User Identity
* **Separated Name Fields:** User identity MUST use separated fields across models, schemas, and frontend interfaces:
  * `first_name`: required string
  * `last_name`: required string
  * `other_names`: optional string (`Optional[str] = None` in Python, `string | null` in TypeScript)
* Never revert to a combined `full_name` field.

### 3. Slot Integrity & Invariant Constraints
* **Unique Payout Order:** In any savings group, each payout slot is strictly unique. Enforced at the database level via:
  ```python
  UniqueConstraint("group_id", "payout_order", name="uq_group_payout_order")
  ```
  Attempting to assign two members to the same `payout_order` MUST raise an `IntegrityError`.
* **Single Membership Per Group:** A user can join a specific group only once:
  ```python
  UniqueConstraint("group_id", "user_id", name="uq_group_user")
  ```

### 4. Strict Enum Union Types
* All status and frequency fields use strict string enums matching across backend and frontend:
  * `CycleFrequency`: `"weekly"` | `"monthly"`
  * `GroupStatus`: `"pending"` | `"active"` | `"completed"`
  * `MemberRole`: `"admin"` | `"member"`
  * `TransactionStatus`: `"pending"` | `"verified"` | `"rejected"` | `"completed"`
  * `SwapStatus`: `"pending"` | `"approved"` | `"rejected"` | `"expired"`
* In `frontend/src/types/index.ts`, enums MUST be defined as explicit strict TypeScript string union types with companion `const` runtime objects.

---

## Backend Architecture & Rules

### 1. Domain-Specific Modular Structure
* All models and schemas are modularized by domain with a single source of truth:
  * `user.py`: `User` model, `UserBase`/`UserCreate`/`UserRead` schemas.
  * `group.py`: `Group` model, `CycleFrequency`, `GroupStatus`, `GroupBase`/`GroupCreate`/`GroupRead` schemas.
  * `membership.py`: `Membership` model, `MemberRole`, `MembershipBase`/`MembershipCreate`/`MembershipRead` schemas.
  * `transaction.py`: `Contribution`, `Payout`, `TransactionStatus`, Contribution and Payout schemas.
  * `swap.py`: `SwapRequest`, `SwapStatus`, `SwapRequestBase`/`SwapRequestCreate`/`SwapRequestRead` schemas.
* **Clean Re-Exports:** Every package (`backend/app/models/__init__.py` and `backend/app/schemas/__init__.py`) cleanly re-exports all entities. Legacy `models.py` and `schemas.py` files act purely as re-export aliases without duplicate class definitions.
* **Primary vs Foreign Keys:** Each table has a single surrogate primary key `id: Mapped[id_pk]`. Foreign keys (`creator_id`, `user_id`, `group_id`, `membership_id`, `requester_id`, `receiver_id`) MUST use `Mapped[UUID] = mapped_column(ForeignKey(...))`. Never reuse `id_pk` on foreign key columns.

### 2. Async SQLAlchemy 2.0 & Database Session Rules
* **Driver & Dialect:** PostgreSQL accessed asynchronously via `asyncpg` (`postgresql+asyncpg://...`).
* **Session Configuration:**
  ```python
  async_session_maker = async_sessionmaker(
      bind=engine,
      class_=AsyncSession,
      expire_on_commit=False,
      autoflush=False,
      autocommit=False,
  )
  ```
  `expire_on_commit=False` is MANDATORY to prevent `MissingGreenlet` errors when accessing object attributes post-commit in async contexts.
* **Session Dependency:** Use `get_db()` async generator dependency yielding active `AsyncSession` instances.
* **Relationship Eager Loading:** Because async SQLAlchemy disables implicit lazy loading, relationship navigation outside of a join/eager-load raises `MissingGreenlet`. Always query with `selectinload(...)` (e.g., `select(Group).options(selectinload(Group.members))` when relationship data is needed.
* **Dynamic Configuration:** Settings are managed via `pydantic-settings` in `backend/app/core/config.py`, dynamically loading `.env` from local or project roots.

### 3. Migrations (Alembic)
* Async migrations configured under `alembic/` with `alembic.ini` at `MyAjo/alembic.ini`.
* `alembic/env.py` dynamically injects the project directory into `sys.path`, loads `target_metadata = Base.metadata` from `backend.app.models`, and uses `settings.DATABASE_URL`.
* Always generate migration scripts inside the container using `docker compose exec backend alembic revision --autogenerate -m "..."`.
* When modifying SQLAlchemy models, you may generate Alembic migration scripts (`alembic revision --autogenerate`), but NEVER execute `alembic upgrade head` automatically—wait for explicit developer review.

---

## Containerization & Environment

### 1. Docker Compose Services (`docker-compose.yml`)
* **`db`**: PostgreSQL 16 Alpine with `myajo_pgdata` named volume and `pg_isready` healthcheck.
* **`backend`**: Python 3.12-slim (`backend/Dockerfile`), depends on `db` (`service_healthy`), runs `entrypoint.sh` applying `alembic upgrade head`, and mounts source code for hot-reloading on port 8000.
* **`frontend`**: Node 20-alpine (`frontend/Dockerfile`), runs Vite dev server with `--host` on port 5173.
* All services run on the custom bridge network `myajo_network`.

### 2. Verification Workflows
* **Database Verification:** Run `PYTHONPATH=. backend/ai-dev/bin/python tests/verify_db.py` inside `MyAjo/` to verify session creation, eager relationship loading, and slot constraint enforcement.
* **Frontend Verification:** Run `npm run build && npm run lint` inside `MyAjo/frontend/`.
* **Compose Verification:** Run `docker compose config` inside `MyAjo/`.
