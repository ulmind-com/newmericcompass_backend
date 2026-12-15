"""A user's suggestion: their thoughts, feelings and ideas for the app."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

SuggestionKind = Literal["idea", "feature", "feeling", "problem", "other"]
SuggestionStatus = Literal["new", "read", "planned", "done", "archived"]


class SuggestionCreate(BaseModel):
    kind: SuggestionKind = "idea"
    message: str = Field(min_length=3, max_length=3000)
    # How they feel about the app, 1 (unhappy) to 5 (delighted). Optional.
    mood: Optional[int] = Field(default=None, ge=1, le=5)
    # Contact is optional: a suggestion can be anonymous.
    name: Optional[str] = Field(default=None, max_length=120)
    contact: Optional[str] = Field(default=None, max_length=160)
    device_id: Optional[str] = Field(default=None, max_length=120)
    platform: Optional[str] = Field(default=None, max_length=20)
    app_version: Optional[str] = Field(default=None, max_length=40)
    language: Optional[str] = Field(default=None, max_length=10)


class SuggestionUpdate(BaseModel):
    status: Optional[SuggestionStatus] = None
    admin_note: Optional[str] = Field(default=None, max_length=2000)


class SuggestionResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    kind: str = "idea"
    message: str
    mood: Optional[int] = None
    name: Optional[str] = None
    contact: Optional[str] = None
    user_email: Optional[str] = None
    device_id: Optional[str] = None
    platform: Optional[str] = None
    app_version: Optional[str] = None
    language: Optional[str] = None
    status: str = "new"
    admin_note: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None


class SuggestionReceipt(BaseModel):
    id: str
    created_at: datetime


class PaginatedSuggestions(BaseModel):
    suggestions: list[SuggestionResponse]
    total_count: int
    new_count: int
    page: int
    page_size: int
