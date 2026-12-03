from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..models.membership import MemberRole


class MembershipBase(BaseModel):
    role: MemberRole = Field(
        default=MemberRole.MEMBER,
        description="Role of the user within the group: 'admin' (creator) or 'member'",
        examples=[MemberRole.MEMBER],
    )
    payout_order: int = Field(
        ...,
        gt=0,
        description="Assigned 1-based payout slot / rotation position",
        examples=[2],
    )


class MembershipCreate(MembershipBase):
    user_id: UUID = Field(
        ...,
        description="UUID of the participating user",
        examples=["3fa85f64-5717-4562-b3fc-2c963f66afa6"],
    )
    group_id: UUID = Field(
        ...,
        description="UUID of the target savings group",
        examples=["8a6e8b41-f76e-4c74-9f4a-7140e6912345"],
    )


class MembershipJoin(BaseModel):
    payout_order: Optional[int] = Field(
        None,
        gt=0,
        description="Desired payout slot number (1 to total_slots). If omitted, the lowest available slot is auto-assigned.",
        examples=[2],
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "payout_order": 2,
            }
        }
    )


class MembershipRead(MembershipBase):
    id: UUID = Field(
        ...,
        description="Surrogate primary key UUID for the membership record",
        examples=["2bc8f312-d981-4c11-bfe3-90d1e4321098"],
    )
    user_id: UUID = Field(
        ...,
        description="UUID of the member user",
        examples=["3fa85f64-5717-4562-b3fc-2c963f66afa6"],
    )
    group_id: UUID = Field(
        ...,
        description="UUID of the savings group",
        examples=["8a6e8b41-f76e-4c74-9f4a-7140e6912345"],
    )
    joined_at: datetime = Field(
        ...,
        description="UTC timestamp when the user joined the group",
        examples=["2026-12-01T00:00:00Z"],
    )

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": "2bc8f312-d981-4c11-bfe3-90d1e4321098",
                "user_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                "group_id": "8a6e8b41-f76e-4c74-9f4a-7140e6912345",
                "role": "member",
                "payout_order": 2,
                "joined_at": "2026-12-01T00:00:00Z",
            }
        },
    )
