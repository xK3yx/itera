import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from passlib.context import CryptContext
from jose import jwt
from datetime import datetime, timedelta, timezone
from app import sign_in_limit, usage
from app.client_address import client_address
from app.database import get_db
from app.models.user import User
from app.recovery import code_hash, make_code, same_code
from app.schemas.auth import (CurrentPassword, PasswordChange, PasswordReset, RecoveryCode, TokenResponse,
                              TokenWithCode, UserLogin, UserRegister, UserResponse)
from app.config import get_settings
from app.middleware.auth_middleware import get_current_user

settings = get_settings()
router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
# Checked when an email has no account, so the time taken doesn't give that away.
NO_ACCOUNT_HASH = pwd_context.hash("no account has this password")
ACCOUNTS_PER_DAY = 10  # new accounts from one address, when USAGE_LIMITS is on
NO_MATCH = "That email and recovery code don't match."


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


# bcrypt takes seconds on a small server: every request runs it in a worker thread (asyncio.to_thread),
# so the others carry on meanwhile.
def create_access_token(user: User) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {"sub": str(user.id), "ver": user.token_version, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def _signed_in(user: User) -> TokenResponse:
    return TokenResponse(access_token=create_access_token(user), user=UserResponse.model_validate(user))


def _with_code(response: Response, user: User, code: str) -> TokenWithCode:
    response.headers["Cache-Control"] = "no-store"
    return TokenWithCode(**_signed_in(user).model_dump(), recovery_code=code)


async def _current_password(db: AsyncSession, request: Request, user: User, password: str) -> None:
    """Refuse a wrong one, counted with the failed sign-ins so it can't be guessed here either."""
    address = client_address(request)
    await sign_in_limit.check(db, user.email, address)
    if not await asyncio.to_thread(verify_password, password, user.hashed_password):
        # Not 401: this sign-in is fine.
        raise HTTPException(status_code=403, detail="That isn't your current password.")
    await sign_in_limit.succeeded(db, user.email, address)


@router.post("/register", response_model=TokenWithCode, status_code=status.HTTP_201_CREATED)
async def register(user_data: UserRegister, request: Request, response: Response,
                   db: AsyncSession = Depends(get_db)):
    ticket = None
    if settings.usage_limits:
        address = usage.address_key(request)
        # Refused before the email is looked at, so the answer says nothing about it.
        ticket = await usage.take(db, "account", ACCOUNTS_PER_DAY, address, address)
        if ticket is None:
            raise HTTPException(status_code=429, detail=(
                f"{ACCOUNTS_PER_DAY} accounts have been made from your network today, the daily limit. "
                "Try again tomorrow."))
    try:
        return await _new_account(db, user_data, response)
    except Exception:
        await db.rollback()
        await usage.give_back(db, ticket)  # no account was made
        await db.commit()
        raise


async def _new_account(db: AsyncSession, user_data: UserRegister, response: Response) -> TokenWithCode:
    # Before the checks: another sign-up can finish while this hashes, and they must see it.
    hashed = await asyncio.to_thread(hash_password, user_data.password)

    # Check if email already exists
    result = await db.execute(select(User).where(User.email == user_data.email))
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )

    # Check if username already exists
    result = await db.execute(select(User).where(User.username == user_data.username))
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already taken"
        )

    # Create new user
    code = make_code()
    new_user = User(
        email=user_data.email,
        username=user_data.username,
        hashed_password=hashed,
        recovery_code_hash=code_hash(code),
    )
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)

    return _with_code(response, new_user, code)


@router.post("/login", response_model=TokenResponse)
async def login(user_data: UserLogin, request: Request, db: AsyncSession = Depends(get_db)):
    address = client_address(request)
    await sign_in_limit.check(db, user_data.email, address)

    # Find user by email
    result = await db.execute(select(User).where(User.email == user_data.email))
    user = result.scalar_one_or_none()

    matches = await asyncio.to_thread(
        verify_password, user_data.password, user.hashed_password if user else NO_ACCOUNT_HASH)
    if not user or not matches:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password"
        )
    await sign_in_limit.succeeded(db, user_data.email, address)

    return _signed_in(user)


@router.post("/reset", response_model=TokenWithCode)
async def reset_password(data: PasswordReset, request: Request, response: Response,
                         db: AsyncSession = Depends(get_db)):
    address = client_address(request)
    await sign_in_limit.check(db, data.email, address)
    user = await db.scalar(select(User).where(User.email == data.email))
    refused = HTTPException(status_code=401, detail=NO_MATCH)
    stored = user.recovery_code_hash if user and user.is_active else None
    if not same_code(data.code, stored):
        raise refused
    code = make_code()
    hashed = await asyncio.to_thread(hash_password, data.password)
    # Only while the old code is still the stored one, so two requests can't both use it.
    changed = await db.execute(
        update(User).where(User.id == user.id, User.recovery_code_hash == stored).values(
            hashed_password=hashed, recovery_code_hash=code_hash(code),
            token_version=User.token_version + 1))
    if not changed.rowcount:
        raise refused
    await db.commit()
    await db.refresh(user)
    await sign_in_limit.succeeded(db, data.email, address)
    return _with_code(response, user, code)


@router.post("/password", response_model=TokenResponse)
async def change_password(data: PasswordChange, request: Request, user: User = Depends(get_current_user),
                          db: AsyncSession = Depends(get_db)):
    await _current_password(db, request, user, data.current_password)
    hashed = await asyncio.to_thread(hash_password, data.password)
    await db.execute(update(User).where(User.id == user.id).values(
        hashed_password=hashed, token_version=User.token_version + 1))
    await db.commit()
    await db.refresh(user)
    return _signed_in(user)  # a new one for here: every earlier one has ended


@router.post("/recovery-code", response_model=RecoveryCode)
async def new_recovery_code(data: CurrentPassword, request: Request, response: Response,
                            user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await _current_password(db, request, user, data.current_password)
    code = make_code()
    user.recovery_code_hash = code_hash(code)
    await db.commit()
    response.headers["Cache-Control"] = "no-store"
    return RecoveryCode(recovery_code=code)


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    return UserResponse.model_validate(current_user)