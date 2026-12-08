"""Public (app-facing) read endpoints: bootstrap config, categories, padas."""

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.config import settings
from app.api.routes.admin_festivals import active_festival
from app.core.database import get_database
from app.domain.padas import COMPASS_CHART
from app.schemas.category import CategoryResponse
from app.schemas.common import serialize_doc, serialize_docs
from app.schemas.applink import ShareSettings
from app.schemas.pada import PadaResponse
from app.schemas.tip import TipResponse

router = APIRouter()

CATEGORIES = "categories"
PADAS = "padas"
TIPS = "tips"


async def _active_categories(db: AsyncIOMotorDatabase) -> list[dict]:
    cursor = db[CATEGORIES].find({"is_active": True}).sort("order", 1)
    return serialize_docs(await cursor.to_list(length=500))


async def _active_padas(db: AsyncIOMotorDatabase) -> list[dict]:
    cursor = db[PADAS].find({"is_active": True}).sort("index", 1)
    return serialize_docs(await cursor.to_list(length=64))


@router.get("/categories", response_model=list[CategoryResponse], summary="Active categories")
async def list_categories(db: AsyncIOMotorDatabase = Depends(get_database)):
    return await _active_categories(db)


@router.get("/padas", response_model=list[PadaResponse], summary="Active 32 padas (compass zones)")
async def list_padas(db: AsyncIOMotorDatabase = Depends(get_database)):
    return await _active_padas(db)


@router.get("/tips", response_model=list[TipResponse], summary="Active daily tips")
async def list_tips(db: AsyncIOMotorDatabase = Depends(get_database)):
    cursor = db[TIPS].find({"is_active": True}).sort("order", 1)
    return serialize_docs(await cursor.to_list(length=500))


@router.get("/tips/{tip_id}", response_model=TipResponse, summary="One daily tip")
async def get_tip(tip_id: str, db: AsyncIOMotorDatabase = Depends(get_database)):
    """The tip a notification was about, fetched on its own.

    A notification carries the tip's id, and the app opens that tip rather than
    the whole list — so the tip has to be reachable even when it has since
    scrolled out of, or been taken off, the list.
    """
    if not ObjectId.is_valid(tip_id):
        raise HTTPException(status_code=404, detail="Tip not found")
    doc = await db[TIPS].find_one({"_id": ObjectId(tip_id), "is_active": True})
    if not doc:
        raise HTTPException(status_code=404, detail="Tip not found")
    return serialize_doc(doc)


@router.get("/zone-significance", summary="The 16 zones and the Brahmasthan: what each governs")
async def zone_significance(db: AsyncIOMotorDatabase = Depends(get_database)):
    """Kept out of /config: it is the longest text the app reads, and only the
    16 Zone Analysis tab needs it, so the app asks for it there and keeps a copy."""
    cursor = db["zone_significance"].find({"is_active": True}).sort("order", 1)
    return serialize_docs(await cursor.to_list(length=17))


@router.get("/colour-guide", summary="The 8-Direction Vastu Colour Guide")
async def colour_guide(db: AsyncIOMotorDatabase = Depends(get_database)):
    """The eight directions' shades and the guide's notes. Asked for by the 7D
    Nexus only, so it is kept out of /config like the zone significances."""
    zones = serialize_docs(await db["colour_guide"].find({"is_active": True}).sort("order", 1).to_list(length=8))
    info = await db["colour_guide_info"].find_one({"_id": "guide"}, {"_id": 0, "updated_at": 0})
    return {"info": info, "zones": zones}


@router.get("/config", summary="App bootstrap: categories + padas in one call")
async def app_config(db: AsyncIOMotorDatabase = Depends(get_database)):
    categories = await _active_categories(db)
    padas = await _active_padas(db)
    links = serialize_docs(
        await db["app_links"].find({"is_active": True}).sort([("section", 1), ("order", 1)]).to_list(length=200)
    )
    days = serialize_docs(
        await db["day_protocols"].find({"is_active": True}).sort("weekday", 1).to_list(length=14)
    )
    running = await active_festival(db)
    festival = serialize_doc(running) if running else None
    share_doc = await db["app_settings"].find_one({"_id": "share"}) or {}
    share_doc.pop("_id", None)
    return {
        "app": {
            "name": "Newmeric Compass",
            "system": "N5-32-pada",
            "theme": {
                "primary": "#FF6A00",
                "primaryDark": "#E8590C",
                "accentSaffron": "#F4A300",
                "accentMaroon": "#7A0C0C",
                "accentGold": "#D4AF37",
                "accentGreen": "#0B6E4F",
            },
        },
        "compass": COMPASS_CHART,
        "support": {
            "acharya_name": settings.ACHARYA_NAME,
            "acharya_phone": settings.ACHARYA_PHONE,
            "acharya_whatsapp": settings.ACHARYA_WHATSAPP or settings.ACHARYA_PHONE,
        },
        "essentials": [l for l in links if l.get("section") == "essentials"],
        "socials": [l for l in links if l.get("section") == "social"],
        "share": ShareSettings(**share_doc).model_dump(),
        "day_protocols": days,
        "festival": festival,
        "categories": categories,
        "padas": padas,
    }
