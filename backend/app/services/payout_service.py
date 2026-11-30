from datetime import datetime, timezone
from decimal import Decimal
from typing import List
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..models.group import Group
from ..models.membership import MemberRole, Membership
from ..models.transaction import Contribution, Payout, TransactionStatus
from ..models.user import User
from ..schemas.transaction import PayoutTrigger


async def trigger_payout(
    db: AsyncSession,
    group_id: UUID,
    current_user: User,
    payload: PayoutTrigger,
) -> Payout:
    """Admin-only endpoint that verifies all members have contributed before disbursing pooled total."""
    # 1. Fetch group with members and users eager loaded
    group_stmt = (
        select(Group)
        .where(Group.id == group_id)
        .options(selectinload(Group.members).selectinload(Membership.user))
    )
    res = await db.execute(group_stmt)
    group = res.scalar_one_or_none()
    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found.",
        )

    # 2. Check admin authorization
    admin_member = next((m for m in group.members if m.user_id == current_user.id), None)
    if not admin_member or admin_member.role != MemberRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only group admins can disburse payouts.",
        )

    # 3. Validate cycle number
    if payload.cycle_number < 1 or payload.cycle_number > group.total_slots:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cycle number must be between 1 and {group.total_slots}.",
        )

    # 4. Prevent duplicate payouts for the same cycle
    existing_payout_stmt = select(Payout).where(
        Payout.group_id == group_id,
        Payout.cycle_number == payload.cycle_number,
    )
    p_res = await db.execute(existing_payout_stmt)
    existing_payout = p_res.scalar_one_or_none()
    if existing_payout:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A payout for cycle {payload.cycle_number} has already been disbursed.",
        )

    # 5. Ensure group has members
    if not group.members:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot disburse payout: Group has no members.",
        )

    # 6. Verify every active member has a VERIFIED contribution for this target cycle
    contrib_stmt = (
        select(Contribution)
        .where(
            Contribution.group_id == group_id,
            Contribution.cycle_number == payload.cycle_number,
            Contribution.status == TransactionStatus.VERIFIED,
        )
        .options(selectinload(Contribution.membership))
    )
    c_res = await db.execute(contrib_stmt)
    verified_contributions = list(c_res.scalars().all())

    verified_membership_ids = {c.membership_id for c in verified_contributions}
    unverified_members = [m for m in group.members if m.id not in verified_membership_ids]

    if unverified_members:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot disburse payout: {len(unverified_members)} member(s) do not have a verified contribution for cycle {payload.cycle_number}.",
        )

    # 7. Locate the member holding that cycle's payout_order
    recipient_member = next((m for m in group.members if m.payout_order == payload.cycle_number), None)
    if not recipient_member:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No member assigned to payout slot {payload.cycle_number}.",
        )

    # 8. Compute pooled total with strict Decimal arithmetic
    pooled_total = sum((c.amount for c in verified_contributions), Decimal("0.00"))
    if payload.amount is not None and payload.amount != pooled_total:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Specified payout amount ({payload.amount}) does not match pooled total ({pooled_total}).",
        )

    # 9. Create and persist completed Payout
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    payout = Payout(
        group_id=group.id,
        membership_id=recipient_member.id,
        cycle_number=payload.cycle_number,
        amount=pooled_total,
        status=TransactionStatus.COMPLETED,
        paid_at=now,
    )
    db.add(payout)
    await db.commit()
    await db.refresh(payout)
    return payout


async def get_group_payouts(
    db: AsyncSession,
    group_id: UUID,
    current_user: User,
) -> List[Payout]:
    """Accessible to all group members to view completed and scheduled cycle payouts."""
    # 1. Verify user membership in group
    group_stmt = (
        select(Group)
        .where(Group.id == group_id)
        .options(selectinload(Group.members))
    )
    res = await db.execute(group_stmt)
    group = res.scalar_one_or_none()
    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found.",
        )

    is_member = any(m.user_id == current_user.id for m in group.members)
    if not is_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this group.",
        )

    # 2. Query payouts with eager loaded relationships
    stmt = (
        select(Payout)
        .where(Payout.group_id == group_id)
        .options(
            selectinload(Payout.membership).selectinload(Membership.user),
            selectinload(Payout.group),
        )
        .order_by(Payout.cycle_number.asc())
    )
    p_res = await db.execute(stmt)
    return list(p_res.scalars().all())
