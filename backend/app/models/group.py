import enum
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, List, Optional
from uuid import UUID
from sqlalchemy import Enum, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, created_at, id_pk

if TYPE_CHECKING:
    from .user import User
    from .membership import Membership
    from .transaction import Contribution, Payout


class CycleFrequency(enum.Enum):
    WEEKLY = "weekly"
    MONTHLY = "monthly"


class GroupStatus(enum.Enum):
    PENDING = "pending"
    ACTIVE = "active"
    COMPLETED = "completed"


class Group(Base):
    __tablename__ = "groups"

    id: Mapped[id_pk]
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[Optional[str]] = mapped_column(String(1000))
    creator_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    total_slots: Mapped[int] = mapped_column(Integer)
    contribution_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    cycle_frequency: Mapped[CycleFrequency] = mapped_column(Enum(CycleFrequency))
    start_date: Mapped[datetime]
    status: Mapped[GroupStatus] = mapped_column(Enum(GroupStatus), default=GroupStatus.PENDING)
    created_at: Mapped[created_at]

    creator: Mapped["User"] = relationship(back_populates="created_groups")
    members: Mapped[List["Membership"]] = relationship(back_populates="group")
    contributions: Mapped[List["Contribution"]] = relationship(back_populates="group")
    payouts: Mapped[List["Payout"]] = relationship(back_populates="group")
