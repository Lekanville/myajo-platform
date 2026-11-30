from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..models.swap import SwapStatus


class SwapRequestBase(BaseModel):
    receiver_id: UUID
    group_id: Optional[UUID] = None


class SwapRequestCreate(SwapRequestBase):
    pass


class SwapRespond(BaseModel):
    action: Optional[str] = Field(None, description="'accept' or 'reject'")
    status: Optional[str] = Field(None, description="'approved' or 'rejected'")


class SwapRequestRead(BaseModel):
    id: UUID
    group_id: UUID
    requester_id: UUID
    receiver_id: UUID
    status: SwapStatus
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)
