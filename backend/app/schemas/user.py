from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserBase(BaseModel):
    email: EmailStr = Field(
        ...,
        description="Unique email address for user authentication and notifications",
        examples=["alice@example.com"],
    )
    username: str = Field(
        ...,
        min_length=3,
        max_length=50,
        pattern="^[a-zA-Z0-9_-]+$",
        description="Unique alphanumeric username (allows hyphens and underscores)",
        examples=["alice_ade"],
    )
    first_name: str = Field(
        ...,
        description="Legal first name of the user",
        examples=["Alice"],
    )
    last_name: str = Field(
        ...,
        description="Legal last name of the user",
        examples=["Ade"],
    )
    other_names: Optional[str] = Field(
        None,
        description="Optional middle or additional given names",
        examples=["Bolu"],
    )
    is_active: bool = Field(
        True,
        description="Indicates whether the user account is active and permitted to log in",
        examples=[True],
    )


class UserCreate(UserBase):
    password: str = Field(
        ...,
        min_length=8,
        description="User password with minimum 8 characters (hashed via Argon2 on storage)",
        examples=["Password123!"],
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "email": "alice@example.com",
                "username": "alice_ade",
                "first_name": "Alice",
                "last_name": "Ade",
                "other_names": "Bolu",
                "is_active": True,
                "password": "Password123!",
            }
        }
    )


class UserRead(UserBase):
    id: UUID = Field(
        ...,
        description="Surrogate primary key UUID for the user",
        examples=["3fa85f64-5717-4562-b3fc-2c963f66afa6"],
    )
    created_at: datetime = Field(
        ...,
        description="UTC timestamp when the user account was registered",
        examples=["2026-12-01T00:00:00Z"],
    )

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                "email": "alice@example.com",
                "username": "alice_ade",
                "first_name": "Alice",
                "last_name": "Ade",
                "other_names": "Bolu",
                "is_active": True,
                "created_at": "2026-12-01T00:00:00Z",
            }
        },
    )
