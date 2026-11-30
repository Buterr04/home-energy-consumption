from typing import Literal

from pydantic import BaseModel, Field

from app.config import DEFAULT_DATA_SOURCE_ID


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=72)
    data_source: str = Field(
        default=DEFAULT_DATA_SOURCE_ID,
        min_length=1,
        max_length=40,
        description="Data source id chosen on the login screen.",
    )


class AuthUser(BaseModel):
    id: int
    username: str
    display_name: str | None
    role: Literal["user", "admin"]


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: AuthUser
    data_source: str
    data_source_name: str


class CurrentUser(BaseModel):
    id: int
    username: str
    display_name: str | None
    role: Literal["user", "admin"]
    is_active: bool
    data_source: str
    data_source_name: str


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=6, max_length=72)
