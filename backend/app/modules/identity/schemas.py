"""Request and response models for the identity API."""

import uuid
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from app.modules.identity.models import Role, User

PASSWORD_MIN = 8
PASSWORD_MAX = 128


def _lower(value: str) -> str:
    return value.lower()


# Emails are compared and stored lower-cased (D-019).
Email = Annotated[EmailStr, AfterValidator(_lower)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class RegisterIn(BaseModel):
    name: Name
    email: Email
    password: Annotated[str, Field(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)]


class LoginIn(BaseModel):
    email: Email
    # No minimum here: a short password is simply wrong, and saying so would leak nothing new.
    password: Annotated[str, Field(min_length=1, max_length=PASSWORD_MAX)]


class OrganiserIn(BaseModel):
    organiser_name: Name


class ProfileIn(BaseModel):
    """Account settings (Milestone 11). The email address can't be changed here."""

    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    organiser_name: Name | None = None


Password = Annotated[str, Field(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)]


class PasswordChangeIn(BaseModel):
    current_password: Annotated[str, Field(min_length=1, max_length=PASSWORD_MAX)]
    new_password: Password  # the same rules as sign-up


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    name: str
    role: Role
    organiser_name: str | None
    email_verified: bool
    has_password: bool

    @classmethod
    def from_user(cls, user: User) -> UserOut:
        return cls(
            id=user.id,
            email=user.email,
            name=user.name,
            role=user.role,
            organiser_name=user.organiser_name,
            email_verified=user.email_verified_at is not None,
            has_password=user.password_hash is not None,
        )


class ProvidersOut(BaseModel):
    google: bool


class TokenIn(BaseModel):
    token: Annotated[str, Field(min_length=16, max_length=200)]


class ForgotPasswordIn(BaseModel):
    email: Email


class ResetPasswordIn(BaseModel):
    token: Annotated[str, Field(min_length=16, max_length=200)]
    password: Annotated[str, Field(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)]


class MessageOut(BaseModel):
    message: str
