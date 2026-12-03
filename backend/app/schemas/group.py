from datetime import datetime
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..models.group import CycleFrequency, GroupStatus
from .membership import MembershipRead


class GroupBase(BaseModel):
    name: str = Field(
        ...,
        description="Human-readable name of the ROSCA savings group",
        examples=["Lagos Wealth Circle"],
    )
    description: Optional[str] = Field(
        None,
        description="Optional detailed description or purpose of the group",
        examples=["Weekly ajo savings circle for tech entrepreneurs"],
    )
    total_slots: int = Field(
        ...,
        gt=1,
        description="Total number of contribution slots / participating members in the rotation",
        examples=[5],
    )
    contribution_amount: Decimal = Field(
        ...,
        gt=0,
        max_digits=12,
        decimal_places=2,
        description="Fixed monetary contribution required per cycle per member (strict 2 decimal places)",
        examples=[Decimal("50000.00")],
    )
    cycle_frequency: CycleFrequency = Field(
        ...,
        description="Frequency at which contribution and payout cycles recur ('weekly' or 'monthly')",
        examples=[CycleFrequency.WEEKLY],
    )
    start_date: datetime = Field(
        ...,
        description="UTC timestamp for cycle 1 commencement",
        examples=["2026-12-01T00:00:00Z"],
    )


class GroupCreate(GroupBase):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "Lagos Wealth Circle",
                "description": "Weekly ajo savings circle for tech entrepreneurs",
                "total_slots": 5,
                "contribution_amount": "50000.00",
                "cycle_frequency": "weekly",
                "start_date": "2026-12-01T00:00:00Z",
            }
        }
    )


class GroupRead(GroupBase):
    id: UUID = Field(
        ...,
        description="Surrogate primary key UUID for the savings group",
        examples=["8a6e8b41-f76e-4c74-9f4a-7140e6912345"],
    )
    creator_id: UUID = Field(
        ...,
        description="User ID of the group creator / initial admin",
        examples=["3fa85f64-5717-4562-b3fc-2c963f66afa6"],
    )
    status: GroupStatus = Field(
        ...,
        description="Lifecycle status of the group: 'pending', 'active', or 'completed'",
        examples=[GroupStatus.ACTIVE],
    )
    created_at: datetime = Field(
        ...,
        description="UTC timestamp when the group was created",
        examples=["2026-12-01T00:00:00Z"],
    )
    members: Optional[List[MembershipRead]] = Field(
        None,
        description="List of member slot allocations and roles within the group",
    )

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": "8a6e8b41-f76e-4c74-9f4a-7140e6912345",
                "name": "Lagos Wealth Circle",
                "description": "Weekly ajo savings circle for tech entrepreneurs",
                "total_slots": 5,
                "contribution_amount": "50000.00",
                "cycle_frequency": "weekly",
                "start_date": "2026-12-01T00:00:00Z",
                "creator_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                "status": "active",
                "created_at": "2026-12-01T00:00:00Z",
                "members": [
                    {
                        "id": "2bc8f312-d981-4c11-bfe3-90d1e4321098",
                        "user_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                        "group_id": "8a6e8b41-f76e-4c74-9f4a-7140e6912345",
                        "role": "admin",
                        "payout_order": 1,
                        "joined_at": "2026-12-01T00:00:00Z",
                    }
                ],
            }
        },
    )
