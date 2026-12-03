# MyAjo - Institutional-Grade Digital ROSCA Platform

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![SQLAlchemy 2.0](https://img.shields.io/badge/SQLAlchemy-2.0_Async-D71F00?logo=sqlalchemy&logoColor=white)](https://www.sqlalchemy.org/)
[![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16_Alpine-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript 5.8](https://img.shields.io/badge/TypeScript-5.8-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Vite](https://img.shields.io/badge/Vite-6.2-646CFF?logo=vite&logoColor=white)](https://vitejs.dev/)
[![Docker Compose](https://img.shields.io/badge/Docker_Compose-Orchestrated-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)

**MyAjo** is a digital Rotating Savings and Credit Association (ROSCA / *Ajo* / *Esusu*) platform that modernizes traditional community peer-to-peer banking. It blends informal cooperative mutual credit with institutional FinTech guarantees: zero-float monetary calculations, deterministic payout queues, atomic peer slot swaps, and dual-tier ledger transparency.

---

## 1. Documentation Index

For in-depth sub-system details and architecture records, explore the dedicated documentation:

* 🏛️ **[Architecture Decision Records (docs/ARCHITECTURE.md)](docs/ARCHITECTURE.md)**: Deep dive into the 5 core ADRs: Zero-Float precision, atomic sentinel slot swaps, async relationship eager loading (`selectinload`), ledger privacy masking, and governed migrations.
* ⚙️ **[Backend Guide (backend/README.md)](backend/README.md)**: Backend directory structure, service layer architecture (`contribution_service.py`, `payout_service.py`, `swap_service.py`), Argon2/JWT security controls, test suite execution, and Alembic workflow.
* 💻 **[Frontend Guide (frontend/README.md)](frontend/README.md)**: React 19/Vite setup, strict TypeScript domain union types, and integration guides for rendering contribution ledgers, payouts, and slot swaps.

---

## 2. System Architecture & Topology

The platform is designed around asynchronous decoupled services, strict schema typing, and isolated container networking:

```
                                  +---------------------------------------+
                                  |              Browser Client           |
                                  +-------------------+-------------------+
                                                      |
                                                      | HTTP / JSON (Port 5173 / 8000)
                                                      v
+-----------------------------------------------------------------------------------------------------------+
|                                  DOCKER COMPOSE NETWORK: myajo_network                                     |
|                                                                                                           |
|   +---------------------------+              +--------------------------------------------------------+   |
|   |         frontend          |              |                        backend                         |   |
|   |      (React 19/Vite)      |              |                   (FastAPI / Python 3.12)              |   |
|   |      Port: 5173:5173      |              |                      Port: 8000:8000                   |   |
|   |   HMR & Node 20-alpine    |              |       Async SQLAlchemy 2.0 / Pydantic v2 / Argon2      |   |
|   +---------------------------+              +---------------------------+----------------------------+   |
|                                                                          |                                |
|                                                                          | asyncpg binary protocol        |
|                                                                          | Port: 5432 (Internal)          |
|                                                                          v                                |
|                                              +--------------------------------------------------------+   |
|                                              |                           db                           |   |
|                                              |                 (PostgreSQL 16 Alpine)                 |   |
|                                              |                   Port: 5432:5432                      |   |
|                                              |             Named Volume: myajo_pgdata                 |   |
|                                              |           Healthcheck: pg_isready -U postgres          |   |
|                                              +--------------------------------------------------------+   |
+-----------------------------------------------------------------------------------------------------------+
```

### Key Technical Stack Components:
- **Frontend:** React 19 SPA running on Node 20-alpine with Vite HMR, TypeScript 5.8 strict compiler options, and responsive Vanilla CSS.
- **Backend:** FastAPI async ASGI application running on Python 3.12-slim with async SQLAlchemy 2.0, Pydantic v2 data validation, and Argon2 password hashing.
- **Database:** PostgreSQL 16 Alpine using the binary `asyncpg` driver for non-blocking I/O.
- **Orchestration:** Docker Compose bridge network (`myajo_network`) with container health checks and persistent storage.

---

## 3. Core ROSCA Domain Workflows & FinTech Guarantees

### 3.1 Strict Financial Precision (Zero-Float Policy)
- Floating-point representations (`float` / `Float`) are prohibited across models, schemas, and computations.
- Database currency columns enforce `Mapped[Decimal] = mapped_column(Numeric(12, 2))`.
- Pydantic models strictly validate amounts: `amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)`.
- Financial arithmetic guarantees exact balance matching: $\sum \text{Contributions} = \text{Payout}$.

### 3.2 Deterministic Slot Allocation & Unique Invariants
- Each ROSCA group consists of $N$ slots corresponding to rotation rounds $1 \dots N$.
- Slot uniqueness is enforced at the database level via `UniqueConstraint("group_id", "payout_order", name="uq_group_payout_order")`.
- Single membership per group is enforced via `UniqueConstraint("group_id", "user_id", name="uq_group_user")`.
- Group creation atomically enrolls the creator as `ADMIN` in payout slot 1.

### 3.3 Contribution Transparency Ledger with Reference Masking
- All members can query the group ledger (`GET /api/v1/groups/{group_id}/contributions`) to audit peer payments.
- **Privacy Masking:** Non-admin members receive masked payment references (e.g., `***9812`), protecting sensitive banking identifiers while allowing peer auditability. Group admins receive full unmasked references for external bank reconciliation.

### 3.4 Admin Verification & 100% Payout Disbursement Precondition
- Contributions enter as `PENDING` and must be reviewed and verified by a group `ADMIN` (`PATCH .../verify`).
- Pooled pot payouts (`POST /api/v1/groups/{group_id}/payouts`) enforce the institutional rule: **A payout for cycle $C$ cannot be disbursed unless 100% of active members possess a `VERIFIED` contribution for cycle $C$.**

### 3.5 Atomic In-Transaction Negative Sentinel Slot Swaps
- Members can propose swapping rotation positions (`POST /api/v1/groups/{group_id}/swaps`).
- When the recipient accepts, the backend executes an atomic three-stage swap using a temporary negative sentinel (`-abs(slot)`) to safely bypass unique constraint collisions within the transaction.

---

## 4. Docker Compose Orchestration

The application services are orchestrated via `docker-compose.yml`:

```yaml
services:
  db:       # PostgreSQL 16 Alpine, persistent volume, pg_isready healthcheck
  backend:  # FastAPI Python 3.12, entrypoint auto-migration, depends on db healthy
  frontend: # Node 20-alpine Vite dev server, depends on backend
```

### Orchestration Guarantees:
- **Startup Order:** `backend` waits for `db` to pass its health check (`pg_isready -U postgres -d myajo`) before initializing.
- **Automatic Migration:** The backend `entrypoint.sh` runs `alembic upgrade head` on startup before launching Uvicorn.
- **Live Code Mounts:** Local source directories (`./backend`, `./frontend`, `./alembic`, `./tests`) are mounted into containers for instant live reloading.
- **Isolated Network:** All containers communicate across the custom bridge network `myajo_network`.

---

## 5. Environment Configuration (`.env`)

Configuration settings are centralized in `.env` (derived from `.env.example`):

| Variable | Description | Default / Example Value |
| :--- | :--- | :--- |
| `POSTGRES_USER` | PostgreSQL superuser username | `postgres` |
| `POSTGRES_PASSWORD` | PostgreSQL superuser password | `postgres` |
| `POSTGRES_DB` | Target PostgreSQL database name | `myajo` |
| `POSTGRES_HOST` | Hostname for local CLI access | `localhost` (Use `db` in Docker) |
| `POSTGRES_PORT` | Published host port for PostgreSQL | `5432` |
| `DATABASE_URL` | Async SQLAlchemy connection string | `postgresql+asyncpg://postgres:postgres@localhost:5432/myajo` |
| `VITE_API_URL` | Base URL used by the frontend to reach API | `http://localhost:8000` |
| `SECRET_KEY` | Secret key for JWT HS256 signatures | *(Minimum 32 character random string)* |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token expiration duration | `1440` (24 hours) |

---

## 6. Quickstart & Deployment

### Step 1: Clone and Configure Environment
```bash
git clone <repository_url>
cd MyAjo
cp .env.example .env
```

### Step 2: Build and Start Containers
```bash
docker compose up --build -d
```
Check status:
```bash
docker compose ps
```

### Step 3: Verify the Running Services
- **Frontend Application:** Open [http://localhost:5173](http://localhost:5173)
- **Interactive Swagger UI:** Open [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc Documentation:** Open [http://localhost:8000/redoc](http://localhost:8000/redoc)
- **Health Check:** `curl http://localhost:8000/health`

### Step 4: Run Verification Tests
Execute the end-to-end integration and relational integrity tests inside the backend container:

```bash
# 1. Run Core ROSCA End-to-End API Tests
docker compose exec backend python tests/test_api.py

# 2. Run Database Relational & Invariant Verification Checks
docker compose exec backend python tests/verify_db.py
```

---

## 7. Interactive API Specification (Swagger & ReDoc)

The backend provides fully enriched OpenAPI 3.1 schemas at `/docs`:
- **Tags:** Segmented into `auth`, `groups`, and `system`.
- **Response Schemas:** Strict Pydantic models with complete response descriptions.
- **Status Codes:** Explicit error contracts (`400 Bad Request`, `401 Unauthorized`, `403 Forbidden`, `404 Not Found`, `409 Conflict`, `422 Unprocessable Entity`).
- **Schema Examples:** Real-world FinTech examples on all request bodies and return objects.

---

## 8. License & Governance

MyAjo is developed following strict financial precision standards and governed migration practices. All rights reserved.
