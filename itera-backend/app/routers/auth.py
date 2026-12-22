from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from passlib.context import CryptContext
from jose import jwt
from datetime import datetime, timedelta, timezone
from app import sign_in_limit, usage
from app.client_address import client_address
from app.database import get_db
from app.models.user import User
from app.schemas.auth import UserRegister, UserLogin, TokenResponse, UserResponse
from app.config import get_settings
from app.middleware.auth_middleware import get_current_user

settings = get_settings()
router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
# Checked when an email has no account, so the time taken doesn't give that away.
NO_ACCOUNT_HASH = pwd_context.hash("no account has this password")
ACCOUNTS_PER_DAY = 10  # new accounts from one address, when USAGE_LIMITS is on


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(user_id: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {"sub": user_id, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(user_data: UserRegister, request: Request, db: AsyncSession = Depends(get_db)):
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
        return await _new_account(db, user_data)
    except Exception:
        await db.rollback()
        await usage.give_back(db, ticket)  # no account was made
        await db.commit()
        raise


async def _new_account(db: AsyncSession, user_data: UserRegister) -> TokenResponse:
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
    new_user = User(
        email=user_data.email,
        username=user_data.username,
        hashed_password=hash_password(user_data.password)
    )
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)

    token = create_access_token(str(new_user.id))

    return TokenResponse(
        access_token=token,
        user=UserResponse.model_validate(new_user)
    )


@router.post("/login", response_model=TokenResponse)
async def login(user_data: UserLogin, request: Request, db: AsyncSession = Depends(get_db)):
    address = client_address(request)
    await sign_in_limit.check(db, user_data.email, address)

    # Find user by email
    result = await db.execute(select(User).where(User.email == user_data.email))
    user = result.scalar_one_or_none()

    matches = verify_password(user_data.password, user.hashed_password if user else NO_ACCOUNT_HASH)
    if not user or not matches:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password"
        )
    await sign_in_limit.succeeded(db, user_data.email, address)

    token = create_access_token(str(user.id))

    return TokenResponse(
        access_token=token,
        user=UserResponse.model_validate(user)
    )


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    return UserResponse.model_validate(current_user)