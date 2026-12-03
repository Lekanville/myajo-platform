from datetime import timezone
from typing import Annotated, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ....db.session import get_db
from ....models.group import Group, GroupStatus
from ....models.membership import MemberRole, Membership
from ....models.user import User
from ....schemas.group import GroupCreate, GroupRead
from ....schemas.membership import MembershipJoin, MembershipRead
from ....schemas.swap import SwapRequestCreate, SwapRequestRead, SwapRespond
from ....schemas.transaction import (
    ContributionRead,
    ContributionSubmit,
    PayoutRead,
    PayoutTrigger,
)
from ....services import contribution_service, payout_service, swap_service
from ...deps import get_current_user

router = APIRouter()


# ==============================================================================
# 1. Groups & Membership
# ==============================================================================


@router.post(
    "",
    response_model=GroupRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new ROSCA savings group",
    response_description="Newly created ROSCA savings group with creator enrolled as admin in slot 1.",
    responses={
        status.HTTP_201_CREATED: {
            "description": "Group created successfully.",
        },
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Unauthorized: Missing, invalid, or expired Bearer token.",
            "content": {
                "application/json": {"example": {"detail": "Not authenticated"}}
            },
        },
        status.HTTP_422_UNPROCESSABLE_ENTITY: {
            "description": "Validation Error: Invalid contribution amount, slot count, frequency, or date.",
        },
    },
)
async def create_group(
    group_in: GroupCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Group:
    """Create a new ROSCA group and atomically assign creator as Admin in payout slot 1.

    Guarantees:
    - Normalizes `start_date` to UTC timezone-naive datetime for asyncpg compatibility.
    - Sets initial group status to `PENDING`.
    - Atomically assigns the creator as `ADMIN` with `payout_order = 1`.
    - Eagerly reloads members with `selectinload` to prevent async `MissingGreenlet` errors.
    """
    # Ensure start_date is stored as timezone-naive UTC for asyncpg compatibility
    start_date = (
        group_in.start_date.astimezone(timezone.utc).replace(tzinfo=None)
        if group_in.start_date.tzinfo
        else group_in.start_date
    )

    new_group = Group(
        name=group_in.name,
        description=group_in.description,
        creator_id=current_user.id,
        total_slots=group_in.total_slots,
        contribution_amount=group_in.contribution_amount,
        cycle_frequency=group_in.cycle_frequency,
        start_date=start_date,
        status=GroupStatus.PENDING,
    )
    db.add(new_group)
    await db.flush()  # Generate group.id

    # Atomically assign creator as ADMIN in slot 1
    admin_membership = Membership(
        user_id=current_user.id,
        group_id=new_group.id,
        role=MemberRole.ADMIN,
        payout_order=1,
    )
    db.add(admin_membership)
    await db.commit()

    # Re-fetch with eager loaded relationships to avoid lazy-load issues
    stmt = (
        select(Group)
        .where(Group.id == new_group.id)
        .options(selectinload(Group.members))
    )
    result = await db.execute(stmt)
    return result.scalar_one()


@router.get(
    "",
    response_model=List[GroupRead],
    summary="List ROSCA savings groups",
    response_description="List of savings groups with nested membership slot allocations.",
    responses={
        status.HTTP_200_OK: {
            "description": "Groups retrieved successfully.",
        },
        status.HTTP_422_UNPROCESSABLE_ENTITY: {
            "description": "Validation Error: Invalid query parameters (skip or limit).",
        },
    },
)
async def list_groups(
    db: Annotated[AsyncSession, Depends(get_db)],
    skip: int = 0,
    limit: int = 100,
) -> List[Group]:
    """Retrieve ROSCA groups with nested members eager loaded.

    Publicly discoverable endpoint supporting offset pagination.
    Uses `selectinload(Group.members)` to safely load membership slot counts.
    """
    stmt = (
        select(Group)
        .options(selectinload(Group.members))
        .offset(skip)
        .limit(limit)
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


@router.get(
    "/{group_id}",
    response_model=GroupRead,
    summary="Get group details by ID",
    response_description="ROSCA group details including all current member allocations.",
    responses={
        status.HTTP_200_OK: {
            "description": "Group details successfully retrieved.",
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Not Found: No group exists with the provided ID.",
            "content": {
                "application/json": {"example": {"detail": "Group not found"}}
            },
        },
        status.HTTP_422_UNPROCESSABLE_ENTITY: {
            "description": "Validation Error: Invalid UUID format for group_id.",
        },
    },
)
async def get_group(
    group_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Group:
    """Retrieve single ROSCA group details by ID with members eager loaded.

    Returns the group configuration, contribution amount, cycle frequency, and member slots.
    """
    stmt = (
        select(Group)
        .where(Group.id == group_id)
        .options(selectinload(Group.members))
    )
    result = await db.execute(stmt)
    group = result.scalar_one_or_none()
    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )
    return group


@router.post(
    "/{group_id}/join",
    response_model=MembershipRead,
    status_code=status.HTTP_201_CREATED,
    summary="Join a ROSCA savings group",
    response_description="Membership successfully established with assigned payout slot order.",
    responses={
        status.HTTP_201_CREATED: {
            "description": "User successfully joined group.",
        },
        status.HTTP_400_BAD_REQUEST: {
            "description": "Bad Request: Group is full, slot out of bounds, or no slots available.",
            "content": {
                "application/json": {"example": {"detail": "Group is already full."}}
            },
        },
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Unauthorized: Missing, invalid, or expired Bearer token.",
            "content": {
                "application/json": {"example": {"detail": "Not authenticated"}}
            },
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Not Found: Target group does not exist.",
            "content": {
                "application/json": {"example": {"detail": "Group not found"}}
            },
        },
        status.HTTP_409_CONFLICT: {
            "description": "Conflict: User already a member or requested payout slot is already taken.",
            "content": {
                "application/json": {"example": {"detail": "You are already a member of this group."}}
            },
        },
        status.HTTP_422_UNPROCESSABLE_ENTITY: {
            "description": "Validation Error: Invalid UUID or malformed payload.",
        },
    },
)
async def join_group(
    group_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    join_in: Optional[MembershipJoin] = None,
) -> Membership:
    """Join a ROSCA group, selecting a requested slot or auto-assigning next available.

    Invariants & Guarantees:
    - User cannot join the same group twice (`uq_group_user`).
    - Cannot exceed `total_slots`.
    - Payout order must be strictly between 1 and `total_slots`.
    - Handles concurrent race conditions by catching `IntegrityError` on `uq_group_payout_order`.
    """
    # Eager load group and existing members
    stmt = (
        select(Group)
        .where(Group.id == group_id)
        .options(selectinload(Group.members))
    )
    result = await db.execute(stmt)
    group = result.scalar_one_or_none()

    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )

    # Check if user is already a member
    if any(m.user_id == current_user.id for m in group.members):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You are already a member of this group.",
        )

    # Check if group is full
    if len(group.members) >= group.total_slots:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Group is already full.",
        )

    taken_slots = {m.payout_order for m in group.members}
    target_slot: int

    if join_in and join_in.payout_order is not None:
        requested_order = join_in.payout_order
        if requested_order < 1 or requested_order > group.total_slots:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Payout order must be between 1 and {group.total_slots}.",
            )
        if requested_order in taken_slots:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Payout slot {requested_order} is already taken.",
            )
        target_slot = requested_order
    else:
        # Auto-assign lowest available slot
        available_slots = [
            slot for slot in range(1, group.total_slots + 1)
            if slot not in taken_slots
        ]
        if not available_slots:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No available slots left in this group.",
            )
        target_slot = available_slots[0]

    # Atomically persist membership, catching database integrity conflicts
    membership = Membership(
        user_id=current_user.id,
        group_id=group.id,
        role=MemberRole.MEMBER,
        payout_order=target_slot,
    )
    db.add(membership)

    try:
        await db.commit()
        await db.refresh(membership)
        return membership
    except IntegrityError as exc:
        await db.rollback()
        err_msg = str(exc.orig) if hasattr(exc, "orig") else str(exc)
        if "uq_group_payout_order" in err_msg or "payout_order" in err_msg:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Payout slot {target_slot} was just taken by another member. Please choose another slot.",
            )
        elif "uq_group_user" in err_msg or "user_id" in err_msg:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You have already joined this group.",
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Could not join group due to a constraint conflict.",
            )


# ==============================================================================
# 2. Contributions & Group Transparency
# ==============================================================================


@router.post(
    "/{group_id}/contributions",
    response_model=ContributionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Submit cycle contribution",
    response_description="Contribution recorded with status 'pending' awaiting verification.",
    responses={
        status.HTTP_201_CREATED: {
            "description": "Contribution submitted successfully.",
        },
        status.HTTP_400_BAD_REQUEST: {
            "description": "Bad Request: Cycle number out of range or contributed amount mismatch.",
            "content": {
                "application/json": {"example": {"detail": "Contribution amount (40000.00) must match group contribution amount (50000.00)."}}
            },
        },
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Unauthorized: Missing, invalid, or expired Bearer token.",
            "content": {
                "application/json": {"example": {"detail": "Not authenticated"}}
            },
        },
        status.HTTP_403_FORBIDDEN: {
            "description": "Forbidden: Authenticated user is not a member of this group.",
            "content": {
                "application/json": {"example": {"detail": "You are not a member of this group."}}
            },
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Not Found: Target savings group does not exist.",
            "content": {
                "application/json": {"example": {"detail": "Group not found."}}
            },
        },
        status.HTTP_409_CONFLICT: {
            "description": "Conflict: Active or verified contribution already exists for this cycle.",
            "content": {
                "application/json": {"example": {"detail": "An active or verified contribution already exists for cycle 1."}}
            },
        },
        status.HTTP_422_UNPROCESSABLE_ENTITY: {
            "description": "Validation Error: Malformed contribution payload or negative amount.",
        },
    },
)
async def submit_contribution(
    group_id: UUID,
    payload: ContributionSubmit,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ContributionRead:
    """Allow any group member to submit their contribution for a cycle with strict Decimal validation.

    Guarantees:
    - Verifies caller holds active membership in the group.
    - Validates cycle number is within 1 to `total_slots`.
    - Enforces exact monetary match to `group.contribution_amount` via `Decimal` comparison.
    - Enforces at most one active or verified contribution per `(group_id, membership_id, cycle_number)`.
    """
    return await contribution_service.submit_contribution(
        db=db,
        group_id=group_id,
        current_user=current_user,
        payload=payload,
    )


@router.get(
    "/{group_id}/contributions",
    response_model=List[ContributionRead],
    summary="Get group contributions transparency ledger",
    response_description="Full contribution audit ledger for the group with privacy-preserving payment references.",
    responses={
        status.HTTP_200_OK: {
            "description": "Transparency ledger successfully retrieved.",
        },
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Unauthorized: Missing, invalid, or expired Bearer token.",
            "content": {
                "application/json": {"example": {"detail": "Not authenticated"}}
            },
        },
        status.HTTP_403_FORBIDDEN: {
            "description": "Forbidden: Caller is not an active member of this group.",
            "content": {
                "application/json": {"example": {"detail": "You are not a member of this group."}}
            },
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Not Found: Group does not exist.",
            "content": {
                "application/json": {"example": {"detail": "Group not found."}}
            },
        },
        status.HTTP_422_UNPROCESSABLE_ENTITY: {
            "description": "Validation Error: Invalid group UUID or cycle number parameter.",
        },
    },
)
async def get_group_contributions(
    group_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    cycle_number: Optional[int] = None,
) -> List[ContributionRead]:
    """Group-wide transparency ledger accessible to all members, masking payment references for non-admins.

    Privacy & Transparency:
    - Group members can inspect payment status of all peers to build trust.
    - Group `ADMIN` sees raw `payment_reference` strings for verification.
    - Regular `MEMBER` accounts receive masked references (e.g., `***9812`) to prevent data leakage.
    - Optional `cycle_number` query parameter filters ledger by specific round.
    """
    return await contribution_service.get_group_contributions(
        db=db,
        group_id=group_id,
        current_user=current_user,
        cycle_number=cycle_number,
    )


@router.patch(
    "/{group_id}/contributions/{contribution_id}/verify",
    response_model=ContributionRead,
    summary="Admin verify a pending contribution",
    response_description="Verified contribution record with recorded payment timestamp.",
    responses={
        status.HTTP_200_OK: {
            "description": "Contribution verified successfully.",
        },
        status.HTTP_400_BAD_REQUEST: {
            "description": "Bad Request: Contribution has already been verified or completed.",
            "content": {
                "application/json": {"example": {"detail": "Contribution cannot be verified because its current status is verified."}}
            },
        },
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Unauthorized: Missing, invalid, or expired Bearer token.",
            "content": {
                "application/json": {"example": {"detail": "Not authenticated"}}
            },
        },
        status.HTTP_403_FORBIDDEN: {
            "description": "Forbidden: Only group admins are authorized to verify contributions.",
            "content": {
                "application/json": {"example": {"detail": "Only group admins can verify contributions."}}
            },
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Not Found: Contribution does not exist in this group.",
            "content": {
                "application/json": {"example": {"detail": "Contribution not found in this group."}}
            },
        },
        status.HTTP_422_UNPROCESSABLE_ENTITY: {
            "description": "Validation Error: Invalid UUID format for group_id or contribution_id.",
        },
    },
)
async def verify_contribution(
    group_id: UUID,
    contribution_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ContributionRead:
    """Admin-only endpoint validating both contribution_id and group_id to mark contribution as VERIFIED.

    Guarantees:
    - Restricts action strictly to users holding `MemberRole.ADMIN` within the group.
    - Scopes contribution query by both `contribution_id` and `group_id` to prevent cross-group tampering.
    - Updates status to `VERIFIED` and stamps UTC `paid_at`.
    """
    return await contribution_service.verify_contribution(
        db=db,
        group_id=group_id,
        contribution_id=contribution_id,
        current_user=current_user,
    )


# ==============================================================================
# 3. Payouts
# ==============================================================================


@router.post(
    "/{group_id}/payouts",
    response_model=PayoutRead,
    status_code=status.HTTP_201_CREATED,
    summary="Admin disburse cycle payout",
    response_description="Pooled cycle pot disbursed and payout record completed.",
    responses={
        status.HTTP_201_CREATED: {
            "description": "Payout disbursed successfully to slot holder.",
        },
        status.HTTP_400_BAD_REQUEST: {
            "description": "Bad Request: Unverified member contributions exist or invalid cycle number.",
            "content": {
                "application/json": {"example": {"detail": "Cannot disburse payout: 1 member(s) do not have a verified contribution for cycle 1."}}
            },
        },
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Unauthorized: Missing, invalid, or expired Bearer token.",
            "content": {
                "application/json": {"example": {"detail": "Not authenticated"}}
            },
        },
        status.HTTP_403_FORBIDDEN: {
            "description": "Forbidden: Only group admins can trigger payout disbursements.",
            "content": {
                "application/json": {"example": {"detail": "Only group admins can disburse payouts."}}
            },
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Not Found: Target savings group not found.",
            "content": {
                "application/json": {"example": {"detail": "Group not found."}}
            },
        },
        status.HTTP_409_CONFLICT: {
            "description": "Conflict: Payout for this cycle has already been disbursed.",
            "content": {
                "application/json": {"example": {"detail": "A payout for cycle 1 has already been disbursed."}}
            },
        },
        status.HTTP_422_UNPROCESSABLE_ENTITY: {
            "description": "Validation Error: Malformed request body or invalid cycle number.",
        },
    },
)
async def disburse_payout(
    group_id: UUID,
    payload: PayoutTrigger,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PayoutRead:
    """Admin-only endpoint verifying all members contributed before disbursing pooled total to slot holder.

    Invariants & FinTech Controls:
    - Requester must be `ADMIN`.
    - Every active member MUST have a `VERIFIED` contribution record for `cycle_number` before release.
    - Disbursed amount strictly equals `len(members) * contribution_amount`.
    - Automatically locates the recipient member where `payout_order == cycle_number`.
    - Prevents double-disbursement via cycle conflict checks.
    """
    return await payout_service.trigger_payout(
        db=db,
        group_id=group_id,
        current_user=current_user,
        payload=payload,
    )


@router.get(
    "/{group_id}/payouts",
    response_model=List[PayoutRead],
    summary="Get group cycle payouts",
    response_description="Historical list of all pooled pot payouts disbursed for this savings group.",
    responses={
        status.HTTP_200_OK: {
            "description": "Group payout history retrieved successfully.",
        },
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Unauthorized: Missing, invalid, or expired Bearer token.",
            "content": {
                "application/json": {"example": {"detail": "Not authenticated"}}
            },
        },
        status.HTTP_403_FORBIDDEN: {
            "description": "Forbidden: Caller is not a member of this savings group.",
            "content": {
                "application/json": {"example": {"detail": "You are not a member of this group."}}
            },
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Not Found: Target savings group not found.",
            "content": {
                "application/json": {"example": {"detail": "Group not found."}}
            },
        },
        status.HTTP_422_UNPROCESSABLE_ENTITY: {
            "description": "Validation Error: Invalid UUID format for group_id.",
        },
    },
)
async def get_group_payouts(
    group_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> List[PayoutRead]:
    """Accessible to all group members to view completed and scheduled cycle payouts.

    Ensures complete financial transparency into when pooled pots were disbursed and to whom.
    """
    return await payout_service.get_group_payouts(
        db=db,
        group_id=group_id,
        current_user=current_user,
    )


# ==============================================================================
# 4. Atomic & Transparent Slot Swaps
# ==============================================================================


@router.post(
    "/{group_id}/swaps",
    response_model=SwapRequestRead,
    status_code=status.HTTP_201_CREATED,
    summary="Propose payout order slot swap",
    response_description="Pending swap proposal created between requester and peer member.",
    responses={
        status.HTTP_201_CREATED: {
            "description": "Swap proposal created successfully.",
        },
        status.HTTP_400_BAD_REQUEST: {
            "description": "Bad Request: Cannot propose a slot swap with yourself.",
            "content": {
                "application/json": {"example": {"detail": "Cannot propose a slot swap with yourself."}}
            },
        },
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Unauthorized: Missing, invalid, or expired Bearer token.",
            "content": {
                "application/json": {"example": {"detail": "Not authenticated"}}
            },
        },
        status.HTTP_403_FORBIDDEN: {
            "description": "Forbidden: Caller is not a member of this group.",
            "content": {
                "application/json": {"example": {"detail": "You are not a member of this group."}}
            },
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Not Found: Group or target peer member not found in this group.",
            "content": {
                "application/json": {"example": {"detail": "Target member not found in this group."}}
            },
        },
        status.HTTP_409_CONFLICT: {
            "description": "Conflict: A pending swap request between these members already exists.",
            "content": {
                "application/json": {"example": {"detail": "A pending swap request between these members already exists."}}
            },
        },
        status.HTTP_422_UNPROCESSABLE_ENTITY: {
            "description": "Validation Error: Malformed receiver_id or payload.",
        },
    },
)
async def propose_swap(
    group_id: UUID,
    payload: SwapRequestCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SwapRequestRead:
    """Allow a group member to propose swapping payout_order with another member in the same group.

    Guarantees:
    - Initiator and recipient must belong to the exact same group.
    - Prevents self-swaps (`requester != receiver`).
    - Prevents multiple concurrent pending swap proposals between the same pair of members.
    - Creates swap in `PENDING` status.
    """
    return await swap_service.propose_swap(
        db=db,
        group_id=group_id,
        current_user=current_user,
        payload=payload,
    )


@router.get(
    "/{group_id}/swaps",
    response_model=List[SwapRequestRead],
    summary="Get group payout order swaps",
    response_description="List of all slot swap proposals and their current resolution status.",
    responses={
        status.HTTP_200_OK: {
            "description": "Group slot swaps retrieved successfully.",
        },
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Unauthorized: Missing, invalid, or expired Bearer token.",
            "content": {
                "application/json": {"example": {"detail": "Not authenticated"}}
            },
        },
        status.HTTP_403_FORBIDDEN: {
            "description": "Forbidden: Caller is not a member of this group.",
            "content": {
                "application/json": {"example": {"detail": "You are not a member of this group."}}
            },
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Not Found: Group does not exist.",
            "content": {
                "application/json": {"example": {"detail": "Group not found."}}
            },
        },
        status.HTTP_422_UNPROCESSABLE_ENTITY: {
            "description": "Validation Error: Invalid UUID format for group_id.",
        },
    },
)
async def get_group_swaps(
    group_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> List[SwapRequestRead]:
    """Accessible to all group members so pending and completed slot swaps are publicly transparent.

    Maintains communal trust by giving every member visibility into rotation changes.
    """
    return await swap_service.get_group_swaps(
        db=db,
        group_id=group_id,
        current_user=current_user,
    )


@router.post(
    "/{group_id}/swaps/{swap_id}/respond",
    response_model=SwapRequestRead,
    summary="Respond to payout order slot swap",
    response_description="Updated swap request with resulting status ('approved' or 'rejected').",
    responses={
        status.HTTP_200_OK: {
            "description": "Swap response processed and slots atomically exchanged if approved.",
        },
        status.HTTP_400_BAD_REQUEST: {
            "description": "Bad Request: Swap is already resolved or invalid action string.",
            "content": {
                "application/json": {"example": {"detail": "Swap request is already approved."}}
            },
        },
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Unauthorized: Missing, invalid, or expired Bearer token.",
            "content": {
                "application/json": {"example": {"detail": "Not authenticated"}}
            },
        },
        status.HTTP_403_FORBIDDEN: {
            "description": "Forbidden: Only the designated recipient can respond to this swap proposal.",
            "content": {
                "application/json": {"example": {"detail": "Only the designated receiver can respond to this swap request."}}
            },
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Not Found: Swap proposal not found in this group.",
            "content": {
                "application/json": {"example": {"detail": "Swap request not found in this group."}}
            },
        },
        status.HTTP_422_UNPROCESSABLE_ENTITY: {
            "description": "Validation Error: Invalid UUID format for group_id or swap_id.",
        },
    },
)
async def respond_to_swap(
    group_id: UUID,
    swap_id: UUID,
    payload: SwapRespond,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SwapRequestRead:
    """Allow receiver to ACCEPT or REJECT. On ACCEPT, atomically exchanges payout slots via negative sentinel.

    Atomic Invariant Handling:
    - Only designated recipient (`swap.receiver`) can accept or reject.
    - If rejected: status is updated to `REJECTED`, no slot changes occur.
    - If accepted: status is updated to `APPROVED`.
    - Payout slot rotation is swapped in an atomic transaction:
      1. Step A: `requester.payout_order = -abs(orig_req_order)` (avoids collision with `uq_group_payout_order`).
      2. Step B: `receiver.payout_order = orig_req_order`.
      3. Step C: `requester.payout_order = orig_rec_order`.
      4. Database transaction is committed.
    """
    return await swap_service.respond_to_swap(
        db=db,
        group_id=group_id,
        swap_id=swap_id,
        current_user=current_user,
        payload=payload,
    )
