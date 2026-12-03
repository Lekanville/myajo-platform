from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....core.security import create_access_token, get_password_hash, verify_password
from ....db.session import get_db
from ....models.user import User
from ....schemas.token import Token
from ....schemas.user import UserCreate, UserRead
from ...deps import get_current_user

router = APIRouter()


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user",
    response_description="User account successfully created with Argon2-hashed password.",
    responses={
        status.HTTP_201_CREATED: {
            "description": "User account created successfully.",
        },
        status.HTTP_409_CONFLICT: {
            "description": "Conflict: An account with this email or username already exists.",
            "content": {
                "application/json": {
                    "example": {"detail": "A user with this email address already exists."}
                }
            },
        },
        status.HTTP_422_UNPROCESSABLE_ENTITY: {
            "description": "Validation Error: Invalid email format, username format, or password constraints.",
        },
    },
)
async def register(
    user_in: UserCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    """Register a new user with Argon2 password hashing.

    Validates that both `email` and `username` are globally unique before persisting.
    Passwords are never stored in plaintext.
    """
    # Check for existing email or username
    existing_query = select(User).where(
        or_(User.email == user_in.email, User.username == user_in.username)
    )
    result = await db.execute(existing_query)
    existing_user = result.scalar_one_or_none()

    if existing_user:
        if existing_user.email == user_in.email:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A user with this email address already exists.",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this username already exists.",
        )

    # Hash password with pwdlib Argon2
    hashed_password = get_password_hash(user_in.password)

    db_user = User(
        email=user_in.email,
        username=user_in.username,
        hashed_password=hashed_password,
        first_name=user_in.first_name,
        last_name=user_in.last_name,
        other_names=user_in.other_names,
        is_active=user_in.is_active,
    )
    db.add(db_user)
    await db.commit()
    await db.refresh(db_user)
    return db_user


@router.post(
    "/login",
    response_model=Token,
    summary="User login with JWT generation",
    response_description="JWT access token generated upon successful credential verification.",
    responses={
        status.HTTP_200_OK: {
            "description": "Authentication successful, returning bearer JWT token.",
        },
        status.HTTP_400_BAD_REQUEST: {
            "description": "Bad Request: Account is deactivated or disabled.",
            "content": {
                "application/json": {
                    "example": {"detail": "Inactive user account"}
                }
            },
        },
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Unauthorized: Incorrect email/username or password.",
            "content": {
                "application/json": {
                    "example": {"detail": "Incorrect username or password"}
                }
            },
        },
        status.HTTP_422_UNPROCESSABLE_ENTITY: {
            "description": "Validation Error: Missing username or password in OAuth2 form-data.",
        },
    },
)
async def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Token:
    """Authenticate user with email or username and password, returns JWT bearer token.

    Verifies Argon2 password hash against database record and issues a signed HS256 JWT access token.
    """
    query = select(User).where(
        or_(
            User.username == form_data.username,
            User.email == form_data.username,
        )
    )
    result = await db.execute(query)
    user = result.scalar_one_or_none()

    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive user account",
        )

    access_token = create_access_token(subject=user.id)
    return Token(access_token=access_token, token_type="bearer")


@router.get(
    "/me",
    response_model=UserRead,
    summary="Get current authenticated user profile",
    response_description="Profile record of the authenticated user identified by the Bearer token.",
    responses={
        status.HTTP_200_OK: {
            "description": "Authenticated user profile successfully retrieved.",
        },
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Unauthorized: Missing, invalid, or expired Bearer token.",
            "content": {
                "application/json": {
                    "example": {"detail": "Could not validate credentials"}
                }
            },
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Not Found: User profile does not exist.",
            "content": {
                "application/json": {
                    "example": {"detail": "User not found"}
                }
            },
        },
    },
)
async def read_current_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Return profile details of the currently logged-in user resolved from the Bearer JWT token."""
    return current_user
