from pydantic import AfterValidator, BaseModel, EmailStr, Field
from pydantic_core import PydanticCustomError
from datetime import datetime
from uuid import UUID
from typing import Annotated, Optional


def _password_rule(value: str) -> str:
    if len(value) < 8:
        raise PydanticCustomError("password_short", "Use at least 8 characters for your password.")
    if len(value.encode()) > 72:  # bcrypt reads no further
        raise PydanticCustomError("password_long", "Use a shorter password: the limit is 72 bytes.")
    return value


# For a password being set. Signing in takes any: an account made before the rule must still get in.
NewPassword = Annotated[str, AfterValidator(_password_rule)]


class UserRegister(BaseModel):
    email: EmailStr
    username: str
    password: NewPassword


class PasswordReset(BaseModel):
    email: EmailStr
    code: str = Field(max_length=100)
    password: NewPassword


class PasswordChange(BaseModel):
    current_password: str
    password: NewPassword


class CurrentPassword(BaseModel):
    current_password: str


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
    has_recovery_code: bool = False

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class TokenWithCode(TokenResponse):
    recovery_code: str  # shown this once


class RecoveryCode(BaseModel):
    recovery_code: str


class TokenData(BaseModel):
    user_id: str | None = None
