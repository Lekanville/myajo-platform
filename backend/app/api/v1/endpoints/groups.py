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
from ...deps import get_current_user

router = APIRouter()


@router.post(
    "",
    response_model=GroupRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new ROSCA savings group",
)
async def create_group(
    group_in: GroupCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Group:
    """Create a new ROSCA group and atomically assign creator as Admin in payout slot 1."""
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
)
async def list_groups(
    db: Annotated[AsyncSession, Depends(get_db)],
    skip: int = 0,
    limit: int = 100,
) -> List[Group]:
    """Retrieve ROSCA groups with nested members eager loaded."""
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
)
async def get_group(
    group_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Group:
    """Retrieve single ROSCA group details by ID with members eager loaded."""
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
)
async def join_group(
    group_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    join_in: Optional[MembershipJoin] = None,
) -> Membership:
    """Join a ROSCA group, selecting a requested slot or auto-assigning next available."""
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
