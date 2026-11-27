from datetime import datetime
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..models.group import CycleFrequency, GroupStatus
from .membership import MembershipRead


class GroupBase(BaseModel):
    name: str
    description: Optional[str] = None
    total_slots: int = Field(gt=1)
    contribution_amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    cycle_frequency: CycleFrequency
    start_date: datetime


class GroupCreate(GroupBase):
    pass


class GroupRead(GroupBase):
    id: UUID
    creator_id: UUID
    status: GroupStatus
    created_at: datetime
    members: Optional[List[MembershipRead]] = None
    model_config = ConfigDict(from_attributes=True)
