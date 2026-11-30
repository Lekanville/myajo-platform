from typing import List
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..models.group import Group
from ..models.membership import Membership
from ..models.swap import SwapRequest, SwapStatus
from ..models.user import User
from ..schemas.swap import SwapRequestCreate, SwapRespond


async def propose_swap(
    db: AsyncSession,
    group_id: UUID,
    current_user: User,
    payload: SwapRequestCreate,
) -> SwapRequest:
    """Allow a group member to propose swapping payout_order with another member in the group."""
    # 1. Fetch group with members and users eager loaded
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

    # 2. Identify requester membership
    requester_membership = next((m for m in group.members if m.user_id == current_user.id), None)
    if not requester_membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this group.",
        )

    # 3. Identify receiver membership by membership_id or user_id
    receiver_membership = next((m for m in group.members if m.id == payload.receiver_id), None)
    if not receiver_membership:
        receiver_membership = next((m for m in group.members if m.user_id == payload.receiver_id), None)

    if not receiver_membership:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target member not found in this group.",
        )

    # 4. Invariant: Cannot propose swap with yourself
    if requester_membership.id == receiver_membership.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot propose a slot swap with yourself.",
        )

    # 5. Check if an active pending swap already exists between these two members
    existing_stmt = select(SwapRequest).where(
        SwapRequest.group_id == group.id,
        SwapRequest.status == SwapStatus.PENDING,
        or_(
            and_(
                SwapRequest.requester_id == requester_membership.id,
                SwapRequest.receiver_id == receiver_membership.id,
            ),
            and_(
                SwapRequest.requester_id == receiver_membership.id,
                SwapRequest.receiver_id == requester_membership.id,
            ),
        ),
    )
    e_res = await db.execute(existing_stmt)
    if e_res.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A pending swap request between these members already exists.",
        )

    # 6. Create SwapRequest in PENDING status
    swap = SwapRequest(
        group_id=group.id,
        requester_id=requester_membership.id,
        receiver_id=receiver_membership.id,
        status=SwapStatus.PENDING,
    )
    db.add(swap)
    await db.commit()
    await db.refresh(swap)
    return swap


async def get_group_swaps(
    db: AsyncSession,
    group_id: UUID,
    current_user: User,
) -> List[SwapRequest]:
    """Retrieve all pending and completed payout-order swaps visible to all group members."""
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

    # 2. Query swaps with eager loaded members and users
    swaps_stmt = (
        select(SwapRequest)
        .where(SwapRequest.group_id == group_id)
        .options(
            selectinload(SwapRequest.requester).selectinload(Membership.user),
            selectinload(SwapRequest.receiver).selectinload(Membership.user),
            selectinload(SwapRequest.group),
        )
        .order_by(SwapRequest.created_at.desc())
    )
    s_res = await db.execute(swaps_stmt)
    return list(s_res.scalars().all())


async def respond_to_swap(
    db: AsyncSession,
    group_id: UUID,
    swap_id: UUID,
    current_user: User,
    payload: SwapRespond,
) -> SwapRequest:
    """Allow the receiver to ACCEPT or REJECT. On ACCEPT, atomically exchange payout orders using negative sentinel."""
    # 1. Fetch swap request validating swap_id and group_id
    stmt = (
        select(SwapRequest)
        .where(SwapRequest.id == swap_id, SwapRequest.group_id == group_id)
        .options(
            selectinload(SwapRequest.requester).selectinload(Membership.user),
            selectinload(SwapRequest.receiver).selectinload(Membership.user),
        )
    )
    res = await db.execute(stmt)
    swap = res.scalar_one_or_none()
    if not swap:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Swap request not found in this group.",
        )

    # 2. Enforce pending state
    if swap.status != SwapStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Swap request is already {swap.status.value}.",
        )

    # 3. Only the designated receiver can respond
    if swap.receiver.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the designated receiver can respond to this swap request.",
        )

    # 4. Parse action
    action_raw = (payload.action or payload.status or "").strip().lower()
    if action_raw in ["accept", "approve", "approved"]:
        action = "accept"
    elif action_raw in ["reject", "rejected"]:
        action = "reject"
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid action. Must be 'accept' or 'reject'.",
        )

    # 5. Handle REJECT
    if action == "reject":
        swap.status = SwapStatus.REJECTED
        await db.commit()
        await db.refresh(swap)
        return swap

    # 6. Handle ACCEPT: Atomically exchange both members' payout_order values
    swap.status = SwapStatus.APPROVED

    requester = swap.requester
    receiver = swap.receiver

    orig_req_order = requester.payout_order
    orig_rec_order = receiver.payout_order

    # Step A: Temporarily assign requester to negative sentinel value
    # to avoid triggering uq_group_payout_order collision
    requester.payout_order = -abs(orig_req_order)
    await db.flush()

    # Step B: Assign receiver to requester's original order
    receiver.payout_order = orig_req_order
    await db.flush()

    # Step C: Assign requester to receiver's original order
    requester.payout_order = orig_rec_order
    await db.flush()

    await db.commit()
    await db.refresh(swap)
    return swap
