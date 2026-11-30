from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..models.group import Group
from ..models.membership import MemberRole, Membership
from ..models.transaction import Contribution, TransactionStatus
from ..models.user import User
from ..schemas.transaction import ContributionRead, ContributionSubmit


def _mask_payment_reference(ref: Optional[str]) -> Optional[str]:
    """Mask raw payment reference for transparency while preserving last 4 characters."""
    if not ref:
        return ref
    if len(ref) <= 4:
        return "****"
    return f"***{ref[-4:]}"


async def submit_contribution(
    db: AsyncSession,
    group_id: UUID,
    current_user: User,
    payload: ContributionSubmit,
) -> Contribution:
    """Submit a contribution for a savings cycle with strict financial precision and duplicate prevention."""
    # 1. Fetch group and eager-load members with their users
    stmt = (
        select(Group)
        .where(Group.id == group_id)
        .options(selectinload(Group.members).selectinload(Membership.user))
    )
    res = await db.execute(stmt)
    group = res.scalar_one_or_none()
    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found.",
        )

    # 2. Resolve membership for authenticated user
    membership = next((m for m in group.members if m.user_id == current_user.id), None)
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this group.",
        )

    # 3. Validate cycle number bounds
    if payload.cycle_number < 1 or payload.cycle_number > group.total_slots:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cycle number must be between 1 and {group.total_slots}.",
        )

    # 4. Strict Decimal arithmetic validation against group contribution amount
    amount_to_contribute = group.contribution_amount
    if payload.amount is not None:
        if payload.amount != group.contribution_amount:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Contribution amount ({payload.amount}) must match group contribution amount ({group.contribution_amount}).",
            )
        amount_to_contribute = payload.amount

    # 5. Enforce one active/verified contribution per (group_id, membership_id, cycle_number)
    duplicate_stmt = select(Contribution).where(
        Contribution.group_id == group.id,
        Contribution.membership_id == membership.id,
        Contribution.cycle_number == payload.cycle_number,
        Contribution.status.in_([
            TransactionStatus.PENDING,
            TransactionStatus.VERIFIED,
            TransactionStatus.COMPLETED,
        ]),
    )
    dup_res = await db.execute(duplicate_stmt)
    existing_active = dup_res.scalar_one_or_none()
    if existing_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"An active or verified contribution already exists for cycle {payload.cycle_number}.",
        )

    # 6. Create contribution in PENDING status
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    contribution = Contribution(
        group_id=group.id,
        membership_id=membership.id,
        cycle_number=payload.cycle_number,
        amount=amount_to_contribute,
        status=TransactionStatus.PENDING,
        payment_reference=payload.payment_reference,
        paid_at=now,
    )
    db.add(contribution)
    await db.commit()
    await db.refresh(contribution)
    return contribution


async def get_group_contributions(
    db: AsyncSession,
    group_id: UUID,
    current_user: User,
    cycle_number: Optional[int] = None,
) -> List[ContributionRead]:
    """Retrieve group-wide transparency ledger, masking payment references for non-admin members."""
    # 1. Verify user membership and role in group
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

    current_member = next((m for m in group.members if m.user_id == current_user.id), None)
    if not current_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this group.",
        )

    is_admin = current_member.role == MemberRole.ADMIN

    # 2. Query contributions with relationships eager loaded
    query = (
        select(Contribution)
        .where(Contribution.group_id == group_id)
        .options(
            selectinload(Contribution.membership).selectinload(Membership.user),
            selectinload(Contribution.group),
        )
        .order_by(Contribution.cycle_number.asc(), Contribution.created_at.asc())
    )
    if cycle_number is not None:
        query = query.where(Contribution.cycle_number == cycle_number)

    c_res = await db.execute(query)
    contributions = list(c_res.scalars().all())

    # 3. Construct masked/unmasked transparency ledger
    ledger: List[ContributionRead] = []
    for c in contributions:
        raw_ref = c.payment_reference
        displayed_ref = raw_ref if is_admin else _mask_payment_reference(raw_ref)
        ledger.append(
            ContributionRead(
                id=c.id,
                group_id=c.group_id,
                membership_id=c.membership_id,
                cycle_number=c.cycle_number,
                amount=c.amount,
                status=c.status,
                payment_reference=displayed_ref,
                paid_at=c.paid_at,
                created_at=c.created_at,
            )
        )
    return ledger


async def verify_contribution(
    db: AsyncSession,
    group_id: UUID,
    contribution_id: UUID,
    current_user: User,
) -> Contribution:
    """Admin-only verification of a pending contribution, validating group_id and contribution_id."""
    # 1. Verify group and admin authorization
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

    current_member = next((m for m in group.members if m.user_id == current_user.id), None)
    if not current_member or current_member.role != MemberRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only group admins can verify contributions.",
        )

    # 2. Fetch contribution validating both contribution_id and group_id
    contrib_stmt = (
        select(Contribution)
        .where(Contribution.id == contribution_id, Contribution.group_id == group_id)
        .options(selectinload(Contribution.membership).selectinload(Membership.user))
    )
    c_res = await db.execute(contrib_stmt)
    contribution = c_res.scalar_one_or_none()
    if not contribution:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Contribution not found in this group.",
        )

    # 3. Ensure contribution is currently PENDING
    if contribution.status != TransactionStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Contribution cannot be verified because its current status is {contribution.status.value}.",
        )

    # 4. Mark VERIFIED
    contribution.status = TransactionStatus.VERIFIED
    if not contribution.paid_at:
        contribution.paid_at = datetime.now(timezone.utc).replace(tzinfo=None)

    await db.commit()
    await db.refresh(contribution)
    return contribution
