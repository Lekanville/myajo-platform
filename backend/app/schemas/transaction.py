from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..models.transaction import TransactionStatus


class ContributionBase(BaseModel):
    cycle_number: int = Field(
        ...,
        gt=0,
        description="Cycle / rotation number for the contribution (1 to total_slots)",
        examples=[1],
    )
    amount: Decimal = Field(
        ...,
        gt=0,
        max_digits=12,
        decimal_places=2,
        description="Monetary contribution amount matching group contribution requirement (strict 2 decimal places)",
        examples=[Decimal("50000.00")],
    )
    payment_reference: Optional[str] = Field(
        None,
        description="External bank transfer reference or transaction receipt ID. Masked for non-admin viewers.",
        examples=["TXN-PAY-20261201-99812"],
    )


class ContributionSubmit(BaseModel):
    cycle_number: int = Field(
        ...,
        gt=0,
        description="Cycle / rotation number to submit contribution for",
        examples=[1],
    )
    payment_reference: Optional[str] = Field(
        None,
        description="Optional payment reference or transaction receipt identifier",
        examples=["TXN-PAY-20261201-99812"],
    )
    amount: Optional[Decimal] = Field(
        None,
        gt=0,
        max_digits=12,
        decimal_places=2,
        description="Optional explicit contribution amount (must match group contribution amount exactly if provided)",
        examples=[Decimal("50000.00")],
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "cycle_number": 1,
                "amount": "50000.00",
                "payment_reference": "TXN-PAY-20261201-99812",
            }
        }
    )


class ContributionCreate(ContributionBase):
    group_id: UUID = Field(
        ...,
        description="UUID of the savings group",
        examples=["8a6e8b41-f76e-4c74-9f4a-7140e6912345"],
    )
    membership_id: UUID = Field(
        ...,
        description="UUID of the contributing membership record",
        examples=["2bc8f312-d981-4c11-bfe3-90d1e4321098"],
    )


class ContributionRead(ContributionBase):
    id: UUID = Field(
        ...,
        description="Surrogate primary key UUID for the contribution transaction",
        examples=["5fa7d10e-0d19-4a92-881c-6d1234567890"],
    )
    group_id: UUID = Field(
        ...,
        description="UUID of the savings group",
        examples=["8a6e8b41-f76e-4c74-9f4a-7140e6912345"],
    )
    membership_id: UUID = Field(
        ...,
        description="UUID of the contributing membership",
        examples=["2bc8f312-d981-4c11-bfe3-90d1e4321098"],
    )
    status: TransactionStatus = Field(
        ...,
        description="Transaction status: 'pending', 'verified', 'rejected', or 'completed'",
        examples=[TransactionStatus.VERIFIED],
    )
    paid_at: Optional[datetime] = Field(
        None,
        description="UTC timestamp when the contribution payment was verified",
        examples=["2026-12-01T00:00:00Z"],
    )
    created_at: datetime = Field(
        ...,
        description="UTC timestamp when the contribution was submitted",
        examples=["2026-12-01T00:00:00Z"],
    )

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": "5fa7d10e-0d19-4a92-881c-6d1234567890",
                "group_id": "8a6e8b41-f76e-4c74-9f4a-7140e6912345",
                "membership_id": "2bc8f312-d981-4c11-bfe3-90d1e4321098",
                "cycle_number": 1,
                "amount": "50000.00",
                "payment_reference": "***9812",
                "status": "verified",
                "paid_at": "2026-12-01T00:00:00Z",
                "created_at": "2026-12-01T00:00:00Z",
            }
        },
    )


class PayoutBase(BaseModel):
    cycle_number: int = Field(
        ...,
        gt=0,
        description="Cycle / rotation number for the pooled payout (1 to total_slots)",
        examples=[1],
    )
    amount: Decimal = Field(
        ...,
        gt=0,
        max_digits=12,
        decimal_places=2,
        description="Disbursed pooled pot amount (total_slots * contribution_amount)",
        examples=[Decimal("250000.00")],
    )


class PayoutTrigger(BaseModel):
    cycle_number: int = Field(
        ...,
        gt=0,
        description="Cycle number to trigger disbursement for. Requires all group members to have verified contributions for this cycle.",
        examples=[1],
    )
    amount: Optional[Decimal] = Field(
        None,
        gt=0,
        max_digits=12,
        decimal_places=2,
        description="Optional expected payout amount (validated against total pooled sum if provided)",
        examples=[Decimal("250000.00")],
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "cycle_number": 1,
                "amount": "250000.00",
            }
        }
    )


class PayoutCreate(PayoutBase):
    group_id: UUID = Field(
        ...,
        description="UUID of the savings group",
        examples=["8a6e8b41-f76e-4c74-9f4a-7140e6912345"],
    )
    membership_id: UUID = Field(
        ...,
        description="UUID of the recipient membership record",
        examples=["2bc8f312-d981-4c11-bfe3-90d1e4321098"],
    )


class PayoutRead(PayoutBase):
    id: UUID = Field(
        ...,
        description="Surrogate primary key UUID for the payout transaction",
        examples=["9ea84c20-7b21-4f93-b452-9c1234567890"],
    )
    group_id: UUID = Field(
        ...,
        description="UUID of the savings group",
        examples=["8a6e8b41-f76e-4c74-9f4a-7140e6912345"],
    )
    membership_id: UUID = Field(
        ...,
        description="UUID of the recipient membership",
        examples=["2bc8f312-d981-4c11-bfe3-90d1e4321098"],
    )
    status: TransactionStatus = Field(
        ...,
        description="Transaction status: 'pending', 'verified', 'rejected', or 'completed'",
        examples=[TransactionStatus.COMPLETED],
    )
    paid_at: Optional[datetime] = Field(
        None,
        description="UTC timestamp when the pooled payout was disbursed to the recipient",
        examples=["2026-12-01T00:00:00Z"],
    )
    created_at: datetime = Field(
        ...,
        description="UTC timestamp when the payout record was created",
        examples=["2026-12-01T00:00:00Z"],
    )

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": "9ea84c20-7b21-4f93-b452-9c1234567890",
                "group_id": "8a6e8b41-f76e-4c74-9f4a-7140e6912345",
                "membership_id": "2bc8f312-d981-4c11-bfe3-90d1e4321098",
                "cycle_number": 1,
                "amount": "250000.00",
                "status": "completed",
                "paid_at": "2026-12-01T00:00:00Z",
                "created_at": "2026-12-01T00:00:00Z",
            }
        },
    )
