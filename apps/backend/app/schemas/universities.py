"""Public university registry schemas (PR U2)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

UniversityType = Literal["public", "private", "college", "other"]


class UniversityPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    slug: str
    short_name: str | None = None
    type: UniversityType
    province: str | None = None
    city: str | None = None
    website: str | None = None


class UniversityListResponse(BaseModel):
    items: list[UniversityPublic]
    next_offset: int | None = None
    total: int | None = None


class UniversityCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=200)
    slug: str = Field(min_length=2, max_length=120)
    short_name: str | None = Field(None, max_length=32)
    type: UniversityType = "other"
    province: str | None = Field(None, max_length=80)
    city: str | None = Field(None, max_length=80)
    website: str | None = Field(None, max_length=500)
    email_domain: str | None = Field(None, max_length=120)


class UniversityUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(None, min_length=2, max_length=200)
    short_name: str | None = Field(None, max_length=32)
    type: UniversityType | None = None
    province: str | None = Field(None, max_length=80)
    city: str | None = Field(None, max_length=80)
    website: str | None = Field(None, max_length=500)
    email_domain: str | None = Field(None, max_length=120)
    is_active: bool | None = None
