from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..models.swap import SwapStatus


class SwapRequestBase(BaseModel):
    receiver_id: UUID = Field(
        ...,
        description="Membership ID or User ID of the peer member to propose swapping payout slots with",
        examples=["2bc8f312-d981-4c11-bfe3-90d1e4321098"],
    )
    group_id: Optional[UUID] = Field(
        None,
        description="Optional group ID if specified in request body (defaults to path parameter)",
        examples=["8a6e8b41-f76e-4c74-9f4a-7140e6912345"],
    )


class SwapRequestCreate(SwapRequestBase):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "receiver_id": "2bc8f312-d981-4c11-bfe3-90d1e4321098",
            }
        }
    )


class SwapRespond(BaseModel):
    action: Optional[str] = Field(
        None,
        description="Response decision: 'accept' (or 'approved') to execute atomic slot swap, 'reject' (or 'rejected') to decline",
        examples=["accept"],
    )
    status: Optional[str] = Field(
        None,
        description="Alternative alias for action: 'approved' or 'rejected'",
        examples=["approved"],
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "action": "accept",
            }
        }
    )


class SwapRequestRead(BaseModel):
    id: UUID = Field(
        ...,
        description="Surrogate primary key UUID for the swap request",
        examples=["7fa2b419-5e12-4d89-9821-3a4b5c6d7e8f"],
    )
    group_id: UUID = Field(
        ...,
        description="UUID of the savings group",
        examples=["8a6e8b41-f76e-4c74-9f4a-7140e6912345"],
    )
    requester_id: UUID = Field(
        ...,
        description="Membership UUID of the member proposing the swap",
        examples=["2bc8f312-d981-4c11-bfe3-90d1e4321098"],
    )
    receiver_id: UUID = Field(
        ...,
        description="Membership UUID of the targeted peer recipient",
        examples=["4ca19b22-8d32-4e01-9c1a-2b3c4d5e6f7a"],
    )
    status: SwapStatus = Field(
        ...,
        description="Current state of the swap request: 'pending', 'approved', 'rejected', or 'expired'",
        examples=[SwapStatus.PENDING],
    )
    created_at: datetime = Field(
        ...,
        description="UTC timestamp when the swap request was created",
        examples=["2026-12-01T00:00:00Z"],
    )
    updated_at: datetime = Field(
        ...,
        description="UTC timestamp when the swap request status was last updated",
        examples=["2026-12-01T00:00:00Z"],
    )

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": "7fa2b419-5e12-4d89-9821-3a4b5c6d7e8f",
                "group_id": "8a6e8b41-f76e-4c74-9f4a-7140e6912345",
                "requester_id": "2bc8f312-d981-4c11-bfe3-90d1e4321098",
                "receiver_id": "4ca19b22-8d32-4e01-9c1a-2b3c4d5e6f7a",
                "status": "pending",
                "created_at": "2026-12-01T00:00:00Z",
                "updated_at": "2026-12-01T00:00:00Z",
            }
        },
    )
