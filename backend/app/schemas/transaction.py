from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, condecimal

from ..models.transaction import TransactionStatus


class ContributionBase(BaseModel):
    cycle_number: int = Field(gt=0)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    payment_reference: Optional[str] = None


class ContributionSubmit(BaseModel):
    cycle_number: int = Field(gt=0)
    payment_reference: Optional[str] = None
    amount: Optional[Decimal] = Field(None, gt=0, max_digits=12, decimal_places=2)


class ContributionCreate(ContributionBase):
    group_id: UUID
    membership_id: UUID


class ContributionRead(ContributionBase):
    id: UUID
    group_id: UUID
    membership_id: UUID
    status: TransactionStatus
    paid_at: Optional[datetime]
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class PayoutBase(BaseModel):
    cycle_number: int = Field(gt=0)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)


class PayoutTrigger(BaseModel):
    cycle_number: int = Field(gt=0)
    amount: Optional[Decimal] = Field(None, gt=0, max_digits=12, decimal_places=2)


class PayoutCreate(PayoutBase):
    group_id: UUID
    membership_id: UUID


class PayoutRead(PayoutBase):
    id: UUID
    group_id: UUID
    membership_id: UUID
    status: TransactionStatus
    paid_at: Optional[datetime]
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)
