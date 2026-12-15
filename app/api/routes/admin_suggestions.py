"""Admin: read the suggestions users send, mark where each one stands, and tidy up."""

from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.database import get_database
from app.core.security import TokenData, get_current_active_admin
from app.schemas.common import now_utc, serialize_doc, serialize_docs
from app.schemas.suggestion import PaginatedSuggestions, SuggestionResponse, SuggestionUpdate

router = APIRouter()
COLL = "suggestions"


@router.get("/", response_model=PaginatedSuggestions)
async def list_suggestions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = Query(None, description="new | read | planned | done | archived"),
    kind: Optional[str] = Query(None),
    q: Optional[str] = Query(None, max_length=100, description="Search the message, name or contact"),
    db: AsyncIOMotorDatabase = Depends(get_database),
    _: TokenData = Depends(get_current_active_admin),
):
    query: dict = {}
    if status:
        query["status"] = status
    if kind:
        query["kind"] = kind
    if q:
        import re
        rx = {"$regex": re.escape(q), "$options": "i"}
        query["$or"] = [{"message": rx}, {"name": rx}, {"contact": rx}, {"user_email": rx}]
    skip = (page - 1) * page_size
    docs = await db[COLL].find(query).sort("created_at", -1).skip(skip).limit(page_size).to_list(length=page_size)
    return PaginatedSuggestions(
        suggestions=serialize_docs(docs),
        total_count=await db[COLL].count_documents(query),
        new_count=await db[COLL].count_documents({"status": "new"}),
        page=page,
        page_size=page_size,
    )


@router.patch("/{suggestion_id}", response_model=SuggestionResponse)
async def update_suggestion(
    suggestion_id: str,
    payload: SuggestionUpdate,
    db: AsyncIOMotorDatabase = Depends(get_database),
    _: TokenData = Depends(get_current_active_admin),
):
    if not ObjectId.is_valid(suggestion_id):
        raise HTTPException(status_code=400, detail="Invalid suggestion id")
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="Nothing to change")
    changes["updated_at"] = now_utc()
    doc = await db[COLL].find_one_and_update(
        {"_id": ObjectId(suggestion_id)}, {"$set": changes}, return_document=True
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Suggestion not found")
    return serialize_doc(doc)


@router.delete("/{suggestion_id}", status_code=204)
async def delete_suggestion(
    suggestion_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),
    _: TokenData = Depends(get_current_active_admin),
):
    if not ObjectId.is_valid(suggestion_id):
        raise HTTPException(status_code=400, detail="Invalid suggestion id")
    result = await db[COLL].delete_one({"_id": ObjectId(suggestion_id)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Suggestion not found")
