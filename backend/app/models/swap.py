import enum
from typing import TYPE_CHECKING
from uuid import UUID
from sqlalchemy import Enum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, created_at, id_pk, updated_at

if TYPE_CHECKING:
    from .group import Group
    from .membership import Membership


class SwapStatus(enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class SwapRequest(Base):
    __tablename__ = "swap_requests"

    id: Mapped[id_pk]
    group_id: Mapped[UUID] = mapped_column(ForeignKey("groups.id"), index=True)
    requester_id: Mapped[UUID] = mapped_column(ForeignKey("memberships.id"), index=True)
    receiver_id: Mapped[UUID] = mapped_column(ForeignKey("memberships.id"), index=True)
    status: Mapped[SwapStatus] = mapped_column(Enum(SwapStatus), default=SwapStatus.PENDING)
    created_at: Mapped[created_at]
    updated_at: Mapped[updated_at]

    group: Mapped["Group"] = relationship()
    requester: Mapped["Membership"] = relationship(foreign_keys=[requester_id])
    receiver: Mapped["Membership"] = relationship(foreign_keys=[receiver_id])
