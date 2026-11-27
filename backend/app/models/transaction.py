import enum
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Optional
from uuid import UUID
from sqlalchemy import Enum, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, created_at, id_pk

if TYPE_CHECKING:
    from .group import Group
    from .membership import Membership


class TransactionStatus(enum.Enum):
    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"
    COMPLETED = "completed"


class Contribution(Base):
    __tablename__ = "contributions"

    id: Mapped[id_pk]
    group_id: Mapped[UUID] = mapped_column(ForeignKey("groups.id"), index=True)
    membership_id: Mapped[UUID] = mapped_column(ForeignKey("memberships.id"), index=True)
    cycle_number: Mapped[int] = mapped_column(Integer)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    status: Mapped[TransactionStatus] = mapped_column(
        Enum(TransactionStatus), default=TransactionStatus.PENDING
    )
    payment_reference: Mapped[Optional[str]] = mapped_column(String(255))
    paid_at: Mapped[Optional[datetime]]
    created_at: Mapped[created_at]

    group: Mapped["Group"] = relationship(back_populates="contributions")
    membership: Mapped["Membership"] = relationship(back_populates="contributions")


class Payout(Base):
    __tablename__ = "payouts"

    id: Mapped[id_pk]
    group_id: Mapped[UUID] = mapped_column(ForeignKey("groups.id"), index=True)
    membership_id: Mapped[UUID] = mapped_column(ForeignKey("memberships.id"), index=True)
    cycle_number: Mapped[int] = mapped_column(Integer)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    status: Mapped[TransactionStatus] = mapped_column(
        Enum(TransactionStatus), default=TransactionStatus.PENDING
    )
    paid_at: Mapped[Optional[datetime]]
    created_at: Mapped[created_at]

    group: Mapped["Group"] = relationship(back_populates="payouts")
    membership: Mapped["Membership"] = relationship(back_populates="payouts")
