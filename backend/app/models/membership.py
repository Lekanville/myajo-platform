import enum
from typing import TYPE_CHECKING, List
from uuid import UUID
from sqlalchemy import Enum, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, created_at, id_pk

if TYPE_CHECKING:
    from .user import User
    from .group import Group
    from .transaction import Contribution, Payout


class MemberRole(enum.Enum):
    ADMIN = "admin"
    MEMBER = "member"


class Membership(Base):
    __tablename__ = "memberships"

    id: Mapped[id_pk]
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    group_id: Mapped[UUID] = mapped_column(ForeignKey("groups.id"), index=True)
    role: Mapped[MemberRole] = mapped_column(Enum(MemberRole), default=MemberRole.MEMBER)
    payout_order: Mapped[int] = mapped_column(Integer)  # The slot position
    joined_at: Mapped[created_at]

    user: Mapped["User"] = relationship(back_populates="memberships")
    group: Mapped["Group"] = relationship(back_populates="members")
    contributions: Mapped[List["Contribution"]] = relationship(back_populates="membership")
    payouts: Mapped[List["Payout"]] = relationship(back_populates="membership")

    __table_args__ = (
        UniqueConstraint("group_id", "payout_order", name="uq_group_payout_order"),
        UniqueConstraint("group_id", "user_id", name="uq_group_user"),
    )
