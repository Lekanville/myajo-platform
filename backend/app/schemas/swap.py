from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from ..models.swap import SwapStatus


class SwapRequestBase(BaseModel):
    group_id: UUID
    receiver_id: UUID


class SwapRequestCreate(SwapRequestBase):
    pass


class SwapRequestRead(BaseModel):
    id: UUID
    group_id: UUID
    requester_id: UUID
    receiver_id: UUID
    status: SwapStatus
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)
