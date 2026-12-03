from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.v1.router import api_router
from .core.config import settings

openapi_tags = [
    {
        "name": "auth",
        "description": "User authentication, registration with Argon2 hashing, and JWT token issuance.",
    },
    {
        "name": "groups",
        "description": (
            "ROSCA (Ajo/Esusu) lifecycle management: group creation, membership slot allocation, "
            "cycle contribution transparency ledgers, admin payout disbursements, and atomic peer-to-peer slot swaps."
        ),
    },
]

app = FastAPI(
    title="MyAjo API",
    description="""
# MyAjo - Digital Rotating Savings and Credit Association (ROSCA / Ajo / Esusu) API

MyAjo provides digital infrastructure for community-based rotating savings circles, combining traditional informal cooperative finance with institutional FinTech guarantees.

### Key Architectural & Domain Guarantees:
* **Zero Float Precision:** Monetary calculations strictly use `Decimal` and database `Numeric(12, 2)` to eliminate floating-point rounding errors.
* **Deterministic Payout Orders:** Payout slots are strictly unique per group via database unique constraints (`uq_group_payout_order`).
* **Atomic Slot Swaps:** Peer-to-peer slot swaps are executed atomically using an in-transaction negative sentinel pattern to guarantee integrity.
* **Group Transparency Ledger:** All group members have full visibility into contribution cycles, member statuses, and pending/completed swaps, while masking sensitive external banking references for non-admins.
* **Asynchronous Integrity:** Fully async SQLAlchemy 2.0 with `expire_on_commit=False` and eager relationship loading (`selectinload`).
    """,
    version="1.0.0",
    openapi_tags=openapi_tags,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api/v1")


@app.get("/", summary="Root API Welcome", tags=["system"])
async def root():
    """Return welcome message and API service identifier."""
    return {"message": "Welcome to MyAjo API", "docs": "/docs", "version": "1.0.0"}


@app.get("/health", summary="Health Check", tags=["system"])
async def health():
    """Service health and liveness probe."""
    return {"status": "ok"}
