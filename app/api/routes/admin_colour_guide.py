"""Admin editing for the 8-Direction Vastu Colour Guide.

Eight rows, one per direction, tied to it by its code: the admin edits them but
does not add or delete them. A row's shade groups are replaced group by group
(changing the Enhance shades leaves Self as it was); the info document is
edited field by field.
"""

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.database import get_database
from app.core.security import TokenData, get_current_active_admin
from app.schemas.colour_guide import (
    ColourGuideInfo,
    ColourGuideInfoUpdate,
    ColourZoneResponse,
    ColourZoneUpdate,
)
from app.schemas.common import now_utc, serialize_doc, serialize_docs

router = APIRouter()

ZONES = "colour_guide"
INFO = "colour_guide_info"
INFO_ID = "guide"


def _oid(value: str) -> ObjectId:
    if not ObjectId.is_valid(value):
        raise HTTPException(status_code=400, detail="Invalid id")
    return ObjectId(value)


@router.get("/zones", response_model=list[ColourZoneResponse], summary="All eight directions")
async def list_zones(
    _: TokenData = Depends(get_current_active_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return serialize_docs(await db[ZONES].find({}).sort("order", 1).to_list(length=8))


@router.put("/zones/{zone_id}", response_model=ColourZoneResponse, summary="Update a direction")
async def update_zone(
    zone_id: str,
    payload: ColourZoneUpdate,
    _: TokenData = Depends(get_current_active_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    if changes:
        changes["updated_at"] = now_utc()
        await db[ZONES].update_one({"_id": _oid(zone_id)}, {"$set": changes})
    doc = await db[ZONES].find_one({"_id": _oid(zone_id)})
    if not doc:
        raise HTTPException(status_code=404, detail="Direction not found")
    return serialize_doc(doc)


@router.get("/info", response_model=ColourGuideInfo, summary="The guide's notes")
async def get_info(
    _: TokenData = Depends(get_current_active_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    doc = await db[INFO].find_one({"_id": INFO_ID})
    if not doc:
        raise HTTPException(status_code=404, detail="Guide not seeded yet")
    return doc


@router.put("/info", response_model=ColourGuideInfo, summary="Update the guide's notes")
async def update_info(
    payload: ColourGuideInfoUpdate,
    _: TokenData = Depends(get_current_active_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    if changes:
        changes["updated_at"] = now_utc()
        await db[INFO].update_one({"_id": INFO_ID}, {"$set": changes})
    doc = await db[INFO].find_one({"_id": INFO_ID})
    if not doc:
        raise HTTPException(status_code=404, detail="Guide not seeded yet")
    return doc
