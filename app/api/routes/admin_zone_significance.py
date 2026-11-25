"""Admin editing for the 16-zone significances.

There are exactly seventeen entries — one per zone and the Brahmasthan — and
each is tied to its place on the dial by its code, so the admin edits them but
does not add or delete them. Edits are field by field: changing the Hindi
"Home" line leaves the English one, and every other line, as it was.
"""

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.database import get_database
from app.core.security import TokenData, get_current_active_admin
from app.schemas.common import now_utc, serialize_doc, serialize_docs
from app.schemas.zone_significance import ZoneSignificanceResponse, ZoneSignificanceUpdate

router = APIRouter()

ZONES = "zone_significance"


def _oid(value: str) -> ObjectId:
    if not ObjectId.is_valid(value):
        raise HTTPException(status_code=400, detail="Invalid id")
    return ObjectId(value)


@router.get("", response_model=list[ZoneSignificanceResponse], summary="All seventeen entries")
async def list_zones(
    _: TokenData = Depends(get_current_active_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return serialize_docs(await db[ZONES].find({}).sort("order", 1).to_list(length=17))


@router.put("/{zone_id}", response_model=ZoneSignificanceResponse, summary="Update an entry")
async def update_zone(
    zone_id: str,
    payload: ZoneSignificanceUpdate,
    _: TokenData = Depends(get_current_active_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    changes = payload.model_dump(exclude_unset=True)
    # A language block is merged line by line ("en.home"), never replaced whole,
    # so an edit to one line cannot blank the others.
    flat: dict = {}
    for key, value in changes.items():
        if key in ("en", "hi") and isinstance(value, dict):
            for line, text in value.items():
                if text is not None:
                    flat[f"{key}.{line}"] = text
        else:
            flat[key] = value
    if flat:
        flat["updated_at"] = now_utc()
        await db[ZONES].update_one({"_id": _oid(zone_id)}, {"$set": flat})
    doc = await db[ZONES].find_one({"_id": _oid(zone_id)})
    if not doc:
        raise HTTPException(status_code=404, detail="Entry not found")
    return serialize_doc(doc)
