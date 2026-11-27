from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..models.membership import MemberRole


class MembershipBase(BaseModel):
    role: MemberRole = MemberRole.MEMBER
    payout_order: int = Field(gt=0)


class MembershipCreate(MembershipBase):
    user_id: UUID
    group_id: UUID


class MembershipJoin(BaseModel):
    payout_order: Optional[int] = Field(None, gt=0)


class MembershipRead(MembershipBase):
    id: UUID
    user_id: UUID
    group_id: UUID
    joined_at: datetime
    model_config = ConfigDict(from_attributes=True)
