"""Registration and sign-in."""

import asyncio
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.auth import DUMMY_HASH, create_access_token, hash_password, verify_password
from backend.api.middleware import LOGIN_LIMIT, limiter
from backend.api.schemas import Credentials, NewAccount, TokenResponse
from backend.core.config import settings
from backend.core.database import get_db
from backend.models.db_models import User

router = APIRouter(prefix="/auth", tags=["auth"])


def _token(user: User) -> TokenResponse:
    return TokenResponse(access_token=create_access_token(user.id), username=user.username)


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(LOGIN_LIMIT)
async def register(
    request: Request, body: NewAccount, db: AsyncSession = Depends(get_db)
) -> TokenResponse:
    """Create an account and sign in."""
    if settings.DEMO_MODE or not settings.ALLOW_REGISTRATION:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Registration is turned off")
    user = User(
        id=uuid4(),
        username=body.username,
        password_hash=await asyncio.to_thread(hash_password, body.password),
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, "That username is taken") from None
    return _token(user)


@router.post("/login", response_model=TokenResponse)
@limiter.limit(LOGIN_LIMIT)
async def login(
    request: Request, body: Credentials, db: AsyncSession = Depends(get_db)
) -> TokenResponse:
    """Exchange a username and password for an access token."""
    user = (
        await db.execute(select(User).where(User.username == body.username))
    ).scalar_one_or_none()
    stored = user.password_hash if user else DUMMY_HASH
    if not await asyncio.to_thread(verify_password, body.password, stored) or user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong username or password")
    return _token(user)


@router.post("/guest", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(LOGIN_LIMIT)
async def guest(request: Request, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    """Demo mode only: a throwaway account with no password."""
    if not settings.DEMO_MODE:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    user = User(id=uuid4(), username=f"guest-{uuid4().hex[:12]}", password_hash="-")
    db.add(user)
    await db.commit()
    return _token(user)
