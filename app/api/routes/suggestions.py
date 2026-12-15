"""Public: a user sends a suggestion — signed in or not — straight to the admin panel."""

from datetime import timedelta

import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.config import settings
from app.core.database import get_database
from app.schemas.common import now_utc
from app.schemas.suggestion import SuggestionCreate, SuggestionReceipt

router = APIRouter()
COLL = "suggestions"

# The same bearer the app sends when signed in, but optional: anyone may suggest.
_optional_bearer = OAuth2PasswordBearer(tokenUrl="api/auth/login", auto_error=False)

# One device can send this many in a day; enough for anyone with ideas, not for a flood.
DAILY_LIMIT = 15


def _email_from(token: str | None) -> str | None:
    if not token:
        return None
    secret = settings.SECRET_KEY or "09d25e094faa6ca2556c818166b7a9563b93f7099f6f0f4caa6cf63b88e8d3e7"
    try:
        payload = jwt.decode(token, secret, algorithms=[settings.ALGORITHM])
    except jwt.PyJWTError:
        return None
    if payload.get("role") == "admin":
        return None
    sub = payload.get("sub")
    return sub.strip().lower() if isinstance(sub, str) else None


@router.post("/", response_model=SuggestionReceipt, status_code=201, summary="Send a suggestion")
async def create_suggestion(
    payload: SuggestionCreate,
    token: str | None = Depends(_optional_bearer),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    message = payload.message.strip()
    if len(message) < 3:
        raise HTTPException(status_code=422, detail="Please write a few words.")

    email = _email_from(token)
    who = {"user_email": email} if email else ({"device_id": payload.device_id} if payload.device_id else None)
    if who:
        since = now_utc() - timedelta(days=1)
        if await db[COLL].count_documents({**who, "created_at": {"$gte": since}}) >= DAILY_LIMIT:
            raise HTTPException(status_code=429, detail="Thank you! You have sent a lot today — please try again tomorrow.")

    doc = {
        **payload.model_dump(),
        "message": message,
        "name": (payload.name or "").strip() or None,
        "contact": (payload.contact or "").strip() or None,
        "user_email": email,
        "status": "new",
        "admin_note": None,
        "created_at": now_utc(),
        "updated_at": None,
    }
    result = await db[COLL].insert_one(doc)
    return SuggestionReceipt(id=str(result.inserted_id), created_at=doc["created_at"])
