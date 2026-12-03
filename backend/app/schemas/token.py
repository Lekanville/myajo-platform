from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class Token(BaseModel):
    access_token: str = Field(
        ...,
        description="JWT bearer access token for authorized API requests",
        examples=["eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIzZmE4NWY2NC01NzE3LTQ1NjItYjNmYy0yYzk2M2Y2NmFmYTYiLCJleHAiOjE3MzMxMjY0MDB9..."],
    )
    token_type: str = Field(
        "bearer",
        description="Token authentication type scheme",
        examples=["bearer"],
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIzZmE4NWY2NC01NzE3LTQ1NjItYjNmYy0yYzk2M2Y2NmFmYTYiLCJleHAiOjE3MzMxMjY0MDB9...",
                "token_type": "bearer",
            }
        }
    )


class TokenPayload(BaseModel):
    sub: Optional[str] = Field(
        None,
        description="Subject claim (user ID) stored inside the JWT token payload",
        examples=["3fa85f64-5717-4562-b3fc-2c963f66afa6"],
    )
