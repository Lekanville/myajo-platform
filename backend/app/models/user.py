from typing import TYPE_CHECKING, List, Optional
from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, created_at, id_pk

if TYPE_CHECKING:
    from .group import Group
    from .membership import Membership


class User(Base):
    __tablename__ = "users"

    id: Mapped[id_pk]
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    other_names: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[created_at]

    memberships: Mapped[List["Membership"]] = relationship(back_populates="user")
    created_groups: Mapped[List["Group"]] = relationship(back_populates="creator")
