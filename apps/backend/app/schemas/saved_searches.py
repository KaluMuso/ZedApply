"""Saved job search presets ΓÇö GET/POST/PATCH/DELETE /users/me/saved-searches."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class SavedSearchFilters(BaseModel):
    """Mirrors GET /jobs query params the frontend serializes from URL state."""

    search: str | None = None
    location: str | None = None
    skills: list[str] | None = None
    employment_type: str | None = None
    work_arrangement: str | None = None
    sort: str | None = None
    has_salary: bool | None = None


class SavedSearchCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    filters: SavedSearchFilters | dict[str, Any] = Field(default_factory=dict)


class SavedSearchUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    filters: SavedSearchFilters | dict[str, Any] | None = None


class SavedSearch(BaseModel):
    id: str
    name: str
    filters: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class SavedSearchListResponse(BaseModel):
    items: list[SavedSearch]