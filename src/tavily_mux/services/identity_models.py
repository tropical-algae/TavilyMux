from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from tavily_mux.domain.access import DEFAULT_GROUP_ID


class GroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100, pattern=r"\S")
    description: str | None = Field(default=None, max_length=2000)


class GroupResponse(GroupCreate):
    id: str
    is_default: bool
    user_count: int
    pool_count: int


class GroupMigration(BaseModel):
    users_target_id: str | None = None
    pools_target_id: str | None = None


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100, pattern=r"\S")
    group_id: str = DEFAULT_GROUP_ID
    scope: Literal["USER", "GUEST"] = "GUEST"


class UserUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100, pattern=r"\S")
    group_id: str | None = None
    scope: Literal["USER", "GUEST"] | None = None
    enabled: bool | None = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    group_id: str
    scope: Literal["USER", "GUEST"]
    enabled: bool
    created_at: datetime


class UserCreated(UserResponse):
    secret: str


class SecretResponse(BaseModel):
    secret: str
