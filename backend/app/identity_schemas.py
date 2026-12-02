from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Password = Annotated[str, StringConstraints(min_length=12, max_length=128)]
Role = Literal["owner", "admin", "member"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Input):
    email: Annotated[EmailStr, Field(max_length=254)]
    password: Annotated[str, Field(min_length=1, max_length=128)]


class Register(Login):
    name: Name
    password: Password


class PasswordChange(Input):
    current_password: Annotated[str, Field(min_length=1, max_length=128)]
    new_password: Password


class OrganizationInput(Input):
    name: Name


class MemberInput(Input):
    user_id: UUID
    role: Literal["admin", "member"]


class Profile(BaseModel):
    id: UUID
    name: str
    email: str
    active_organization_id: UUID | None


class SessionView(BaseModel):
    id: UUID
    created_at: datetime
    expires_at: datetime
    current: bool


class OrganizationView(BaseModel):
    id: UUID
    name: str
    role: Role


class MemberView(BaseModel):
    id: UUID
    name: str
    role: Role


class Accepted(BaseModel):
    status: Literal["accepted"] = "accepted"
