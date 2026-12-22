from pydantic import BaseModel, EmailStr, field_validator
from pydantic_core import PydanticCustomError
from datetime import datetime
from uuid import UUID
from typing import Optional


class UserRegister(BaseModel):
    email: EmailStr
    username: str
    password: str

    # Sign-up only: an account made before this rule must still be able to sign in.
    @field_validator("password")
    @classmethod
    def password_length(cls, value: str) -> str:
        if len(value) < 8:
            raise PydanticCustomError("password_short", "Use at least 8 characters for your password.")
        if len(value.encode()) > 72:  # bcrypt reads no further
            raise PydanticCustomError("password_long", "Use a shorter password: the limit is 72 bytes.")
        return value


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: UUID
    email: str
    username: str
    is_active: bool
    created_at: datetime
    full_name: Optional[str] = None
    bio: Optional[str] = None
    github_url: Optional[str] = None
    linkedin_url: Optional[str] = None
    education: Optional[str] = None
    current_role: Optional[str] = None
    primary_domain: Optional[str] = None
    experience_years: Optional[int] = None
    tech_stack: Optional[list[str]] = None
    profile_completed: bool = False

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class TokenData(BaseModel):
    user_id: str | None = None
