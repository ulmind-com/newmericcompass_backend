"""Reading a whole property: every placement through the compass's own rules.

A room is read exactly as the compass reads a placement at the centre of its
zone (the same rule lookup, the same fallbacks), so an audit can never say
something about a kitchen in the South-East that the compass does not.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import HTTPException
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.routes.vastu import _resolve
from app.domain.padas import DIRECTION_16, DIRECTION_16_FULL
from app.schemas.audit import (
    AuditConfig,
    AuditRequest,
    AuditResult,
    RoomResult,
    ScoreBand,
    ZoneInfo,
    ZoneResult,
)

CONFIG = "audit_config"
CONFIG_ID = "audit"
REPORTS = "audit_reports"

ORDER = ["bad", "average", "good", "excellent"]   # weakest first


async def load_config(db: AsyncIOMotorDatabase) -> AuditConfig:
    doc = await db[CONFIG].find_one({"_id": CONFIG_ID}, {"_id": 0, "updated_at": 0})
    return AuditConfig(**(doc or {}))


def band_for(score: int, bands: list[ScoreBand]) -> ScoreBand:
    for b in sorted(bands, key=lambda b: b.min, reverse=True):
        if score >= b.min:
            return b
    return ScoreBand(min=0, label="—", tone="average")


async def run_audit(db: AsyncIOMotorDatabase, req: AuditRequest, *, locked: bool) -> AuditResult:
    cfg = await load_config(db)
    ptype = next((p for p in cfg.property_types if p.key == req.property_type and p.is_active), None)
    if ptype is None:
        raise HTTPException(status_code=422, detail="Unknown property type.")
    if len(req.rooms) < cfg.min_rooms:
        raise HTTPException(status_code=422, detail=f"Mark at least {cfg.min_rooms} rooms.")

    slugs = {r.category_slug for r in req.rooms}
    cats = {c["slug"]: c for c in await db.categories.find(
        {"slug": {"$in": list(slugs)}, "is_active": {"$ne": False}}, {"slug": 1, "name": 1}).to_list(length=100)}
    zone_docs = {z["code"]: z for z in await db.zone_significance.find(
        {}, {"code": 1, "title": 1, "emoji": 1, "deity": 1, "element": 1}).to_list(length=20)}
    by_key = {r.key: r for r in ptype.rooms}

    rooms: list[RoomResult] = []
    for placed in req.rooms:
        dir16 = placed.dir16.upper()
        if dir16 not in DIRECTION_16:
            raise HTTPException(status_code=422, detail=f"Unknown direction {placed.dir16}.")
        cat = cats.get(placed.category_slug)
        if cat is None:
            raise HTTPException(status_code=422, detail=f"Unknown room {placed.category_slug}.")
        conf_room = by_key.get(placed.key) if placed.key else None
        # A config room is read with the category the admin set for it, never
        # the one the phone sent, so an old app cannot mis-file a room.
        if conf_room and conf_room.category_slug != placed.category_slug:
            raise HTTPException(status_code=422, detail=f"{conf_room.label} has changed; reload the audit.")

        # The centre of the zone, as the compass reads it there.
        centre = DIRECTION_16.index(dir16) * 22.5
        hit = await _resolve(db, placed.category_slug, centre)
        verdict = hit.verdict.value
        pada = hit.pada
        z = zone_docs.get(dir16) or {}
        rooms.append(RoomResult(
            key=placed.key,
            label=(conf_room.label if conf_room else (placed.label or cat["name"])).strip(),
            category_slug=placed.category_slug,
            category_name=cat["name"],
            dir16=dir16,
            dir16_full=DIRECTION_16_FULL[dir16],
            degree=placed.degree,
            pada_code=pada.code,
            verdict=verdict,
            points=int(cfg.verdict_points.get(verdict, 50)),
            weight=conf_room.weight if conf_room else 1,
            effects=[] if locked else hit.effects,
            treatments=[] if locked else hit.treatments,
            notes=None if locked else hit.notes,
            is_configured=hit.is_configured,
            zone=ZoneInfo(
                title=z.get("title"), emoji=z.get("emoji"), deity=z.get("deity"), element=z.get("element"),
                life_aspect=pada.life_aspect, organ=pada.organ,
            ),
        ))

    total_w = sum(r.weight for r in rooms) or 1
    score = round(sum(r.points * r.weight for r in rooms) / total_w)

    counts = {t: 0 for t in ORDER}
    for r in rooms:
        counts[r.verdict] += 1

    zones: list[ZoneResult] = []
    for code in DIRECTION_16:
        here = [r for r in rooms if r.dir16 == code]
        if not here:
            continue
        zones.append(ZoneResult(
            code=code,
            full=DIRECTION_16_FULL[code],
            verdict=min((r.verdict for r in here), key=ORDER.index),
            score=round(sum(r.points for r in here) / len(here)),
            rooms=[r.label for r in here],
            info=here[0].zone,
        ))

    return AuditResult(
        property_type=ptype.key,
        property_type_name=ptype.name,
        property_name=(req.property_name or "").strip() or None,
        owner_name=(req.owner_name or "").strip() or None,
        score=score,
        band=band_for(score, cfg.bands),
        counts=counts,
        rooms=rooms,
        zones=zones,
        locked=locked,
    )


def summary(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(doc["_id"]),
        "created_at": doc["created_at"],
        "property_type": doc["property_type"],
        "property_type_name": doc.get("property_type_name", doc["property_type"]),
        "property_name": doc.get("property_name"),
        "owner_name": doc.get("owner_name"),
        "score": doc["score"],
        "band": doc["band"],
        "room_count": len(doc.get("rooms") or []),
        "user_email": doc.get("user_email"),
        "user_name": doc.get("user_name"),
    }


def full(doc: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in doc.items() if k != "_id"}
    out["id"] = str(doc["_id"])
    return out


def as_oid(value: str) -> Optional[Any]:
    from bson import ObjectId
    return ObjectId(value) if ObjectId.is_valid(value) else None


def is_free(cfg: AuditConfig) -> bool:
    """Whether the admin is giving the report away today (India time)."""
    if not cfg.free_access:
        return False
    if not cfg.free_until:
        return True
    today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date().isoformat()
    return today <= cfg.free_until
