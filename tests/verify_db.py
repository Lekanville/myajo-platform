import asyncio
from datetime import datetime, timezone
from decimal import Decimal
import os
from pathlib import Path
import sys
import uuid

# Add project root (MyAjo) to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from backend.app.core.config import settings
from backend.app.db.session import async_session_maker, engine, get_db
from backend.app.models import (
    Contribution,
    CycleFrequency,
    Group,
    GroupStatus,
    MemberRole,
    Membership,
    Payout,
    SwapRequest,
    SwapStatus,
    TransactionStatus,
    User,
)


async def verify_async_database():
    print(f"Connecting to database: {settings.DATABASE_URL}")

    # -------------------------------------------------------------
    # 1. Test Async Session Creation & Dependency
    # -------------------------------------------------------------
    print("\n--- 1. Testing Async Session Creation & Dependency ---")
    async for session in get_db():
        assert session.is_active, "Session from get_db() should be active"
        result = await session.execute(select(1))
        assert result.scalar() == 1, "SELECT 1 should return 1"
        print("✓ Async session dependency (get_db) verified.")

    async with async_session_maker() as session:
        assert session.is_active, "Session from async_session_maker() should be active"
        # Confirm expire_on_commit is False on the underlying session
        assert session.sync_session.expire_on_commit is False, "expire_on_commit must be False"
        print("✓ async_session_maker with expire_on_commit=False verified.")

    # -------------------------------------------------------------
    # 2. Test Model Creation & Clean Relationship Loading
    # -------------------------------------------------------------
    print("\n--- 2. Testing Model Relationships & Async Eager Loading ---")
    test_run_id = uuid.uuid4().hex[:8]
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    async with async_session_maker() as session:
        # Create users
        user1 = User(
            id=uuid.uuid4(),
            email=f"user1_{test_run_id}@example.com",
            username=f"user1_{test_run_id}",
            hashed_password="hashed_pw_1",
            first_name="Alice",
            last_name="Smith",
        )
        user2 = User(
            id=uuid.uuid4(),
            email=f"user2_{test_run_id}@example.com",
            username=f"user2_{test_run_id}",
            hashed_password="hashed_pw_2",
            first_name="Bob",
            last_name="Jones",
            other_names="Charlie",
        )
        session.add_all([user1, user2])
        await session.flush()

        # Create group
        group = Group(
            id=uuid.uuid4(),
            name=f"Savings Circle {test_run_id}",
            description="Test Ajo group for database verification",
            creator_id=user1.id,
            total_slots=5,
            contribution_amount=Decimal("250.00"),
            cycle_frequency=CycleFrequency.MONTHLY,
            start_date=now,
            status=GroupStatus.ACTIVE,
        )
        session.add(group)
        await session.flush()

        # Create memberships
        membership1 = Membership(
            id=uuid.uuid4(),
            user_id=user1.id,
            group_id=group.id,
            role=MemberRole.ADMIN,
            payout_order=1,
        )
        membership2 = Membership(
            id=uuid.uuid4(),
            user_id=user2.id,
            group_id=group.id,
            role=MemberRole.MEMBER,
            payout_order=2,
        )
        session.add_all([membership1, membership2])
        await session.flush()

        # Create contribution
        contribution = Contribution(
            id=uuid.uuid4(),
            group_id=group.id,
            membership_id=membership1.id,
            cycle_number=1,
            amount=Decimal("250.00"),
            status=TransactionStatus.VERIFIED,
            payment_reference=f"REF-{test_run_id}-001",
            paid_at=now,
        )
        session.add(contribution)

        # Create payout
        payout = Payout(
            id=uuid.uuid4(),
            group_id=group.id,
            membership_id=membership1.id,
            cycle_number=1,
            amount=Decimal("500.00"),
            status=TransactionStatus.COMPLETED,
            paid_at=now,
        )
        session.add(payout)

        # Create swap request
        swap = SwapRequest(
            id=uuid.uuid4(),
            group_id=group.id,
            requester_id=membership1.id,
            receiver_id=membership2.id,
            status=SwapStatus.PENDING,
        )
        session.add(swap)

        await session.commit()
        print("✓ Test entities committed successfully.")

        # Test expire_on_commit=False prevents MissingGreenlet on committed objects
        assert user1.first_name == "Alice"
        assert group.name == f"Savings Circle {test_run_id}"
        print("✓ Post-commit attribute access verified without reload error.")

    # Query in a separate session with clean async eager loading (selectinload)
    async with async_session_maker() as session:
        stmt = (
            select(Group)
            .where(Group.id == group.id)
            .options(
                selectinload(Group.creator),
                selectinload(Group.members).selectinload(Membership.user),
                selectinload(Group.contributions),
                selectinload(Group.payouts),
            )
        )
        result = await session.execute(stmt)
        loaded_group = result.scalar_one()

        # Validate all relationships loaded cleanly
        assert loaded_group.creator.id == user1.id
        assert loaded_group.creator.username == user1.username
        assert len(loaded_group.members) == 2
        member_usernames = {m.user.username for m in loaded_group.members}
        assert member_usernames == {user1.username, user2.username}
        assert len(loaded_group.contributions) == 1
        assert loaded_group.contributions[0].amount == Decimal("250.00")
        assert len(loaded_group.payouts) == 1
        assert loaded_group.payouts[0].amount == Decimal("500.00")
        print("✓ Group relationships loaded and navigated cleanly.")

        # Query SwapRequest with relationships
        swap_stmt = (
            select(SwapRequest)
            .where(SwapRequest.id == swap.id)
            .options(
                selectinload(SwapRequest.group),
                selectinload(SwapRequest.requester).selectinload(Membership.user),
                selectinload(SwapRequest.receiver).selectinload(Membership.user),
            )
        )
        swap_res = await session.execute(swap_stmt)
        loaded_swap = swap_res.scalar_one()
        assert loaded_swap.requester.user.username == user1.username
        assert loaded_swap.receiver.user.username == user2.username
        assert loaded_swap.group.name == group.name
        print("✓ SwapRequest relationships loaded and navigated cleanly.")

    # -------------------------------------------------------------
    # 3. Test Unique payout_order Constraint (IntegrityError)
    # -------------------------------------------------------------
    print("\n--- 3. Testing Unique payout_order Per Group Constraint ---")
    async with async_session_maker() as session:
        # Create a 3rd user attempting to claim slot 1 (already taken by membership1)
        user3 = User(
            id=uuid.uuid4(),
            email=f"user3_{test_run_id}@example.com",
            username=f"user3_{test_run_id}",
            hashed_password="hashed_pw_3",
            first_name="Eve",
            last_name="Williams",
        )
        session.add(user3)
        await session.flush()

        # Duplicate payout_order = 1 for the same group
        duplicate_membership = Membership(
            id=uuid.uuid4(),
            user_id=user3.id,
            group_id=group.id,
            role=MemberRole.MEMBER,
            payout_order=1,  # Conflict with membership1 (payout_order=1)
        )
        session.add(duplicate_membership)

        integrity_error_raised = False
        try:
            await session.commit()
        except IntegrityError as exc:
            integrity_error_raised = True
            await session.rollback()
            print(f"✓ IntegrityError correctly raised on duplicate payout_order: {exc.orig}")

        assert integrity_error_raised, "Expected IntegrityError for duplicate payout_order, but none was raised!"

    # -------------------------------------------------------------
    # 4. Clean up test records
    # -------------------------------------------------------------
    async with async_session_maker() as session:
        # Clean up records for this test run
        await session.execute(
            SwapRequest.__table__.delete().where(SwapRequest.group_id == group.id)
        )
        await session.execute(
            Payout.__table__.delete().where(Payout.group_id == group.id)
        )
        await session.execute(
            Contribution.__table__.delete().where(Contribution.group_id == group.id)
        )
        await session.execute(
            Membership.__table__.delete().where(Membership.group_id == group.id)
        )
        await session.execute(
            Group.__table__.delete().where(Group.id == group.id)
        )
        await session.execute(
            User.__table__.delete().where(
                User.id.in_([user1.id, user2.id, user3.id])
            )
        )
        await session.commit()
        print("✓ Test cleanup completed.")

    print("\n==========================================")
    print("ALL DATABASE VERIFICATION CHECKS PASSED! 🎉")
    print("==========================================")


if __name__ == "__main__":
    asyncio.run(verify_async_database())
