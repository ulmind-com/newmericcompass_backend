"""Reading a whole property: every placement through the compass's own rules.

A room is read exactly as the compass reads a placement at the centre of its
zone (the same rule lookup, the same fallbacks), so an audit can never say
something about a kitchen in the South-East that the compass does not.

The main entrance is read from the client's 32-entrance data instead — the
pada's entrance rating, its Vastu association and its challenges — because
that is what the 32 Entrances tab tells the same user about the same door.
"""

import re

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import HTTPException
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.routes.vastu import _resolve
from app.domain.padas import DIRECTION_16, DIRECTION_16_FULL, all_padas
from app.schemas.audit import (
    ENTRANCE_POINTS,
    ENTRANCE_TONES,
    AuditConfig,
    AuditRequest,
    AuditResult,
    PadaInfo,
    PadaResult,
    RoomResult,
    ScoreBand,
    ZoneInfo,
    ZoneResult,
)

CONFIG = "audit_config"
CONFIG_ID = "audit"
REPORTS = "audit_reports"

ORDER = ["bad", "average", "good", "excellent"]   # weakest first

# Categories whose room is a main entrance unless the admin says otherwise.
ENTRANCE_SLUGS = {"main-entrance"}
# Padas in reading order: N1–N8, E1–E8, S1–S8, W1–W8 (clockwise from N1).
PADA_ORDER = [f"{q}{n}" for q in "NESW" for n in range(1, 9)]


async def load_padas(db: AsyncIOMotorDatabase) -> dict[str, dict]:
    """Every pada as the app sees it: the built-in defaults under the admin's edits."""
    stored = {d["code"]: d for d in await db.padas.find({}, {"_id": 0}).to_list(length=64)}
    return {p["code"]: {**p, **stored.get(p["code"], {})} for p in all_padas()}


def pada_info(p: dict) -> PadaInfo:
    return PadaInfo(
        code=p["code"], name=p.get("name"), lord=p.get("lord"), deity_english=p.get("deity_english"),
        start_deg=p.get("start_deg"), end_deg=p.get("end_deg"), life_aspect=p.get("life_aspect"),
        rating=(p.get("entrance_rating") or None), rating_label=p.get("entrance_rating_label"),
        rating_category=p.get("entrance_rating_category"), rating_color=p.get("entrance_rating_color"),
        association=p.get("vastu_association"),
    )


def challenge_points(text: str | None) -> list[str]:
    """The pada's entrance challenges, one point each, as the data writes them.

    The text is a run of paragraphs; some paragraphs carry a point's heading
    and its body on two lines, so blank lines are what separate the points.
    """
    if not text:
        return []
    out: list[str] = []
    for raw in re.split(r"\n\s*\n", text):
        part = re.sub(r"\s+", " ", raw).strip()
        # A paragraph that opens in lower case is the tail of the point above
        # it, cut by a stray blank line ("...negative energy" / "flows. 4. …").
        if part and part[0].islower() and out:
            m = re.match(r"([^.]*\.)\s*(.*)", part)
            if m:
                out[-1] = f"{out[-1]} {m.group(1)}"
                part = m.group(2).strip()
        if part:
            out.append(part)
    return out


async def entrance_treatments(db: AsyncIOMotorDatabase, code: str, tone: str, rule_cache: dict) -> list[str]:
    """Remedies for an entrance of this standing, from the entrance rules.

    The pada's own rule when it reads the same; otherwise the nearest pada
    whose entrance rule carries this verdict, so a door the client's data rates
    Avoid gets the remedies written for a door that needs them.
    """
    if "rows" not in rule_cache:
        rows = await db.vastu_rules.find(
            {"category_slug": {"$in": list(ENTRANCE_SLUGS)}, "is_active": {"$ne": False}},
            {"pada_code": 1, "verdict": 1, "treatments": 1},
        ).to_list(length=200)
        rule_cache["rows"] = {r["pada_code"]: r for r in rows if r.get("treatments")}
    rows = rule_cache["rows"]
    ring = [p["code"] for p in sorted(all_padas(), key=lambda p: p["index"])]
    i = ring.index(code) if code in ring else 0
    for step in range(len(ring)):
        for j in ((i + step) % 32, (i - step) % 32):
            r = rows.get(ring[j])
            if r and r.get("verdict") == tone:
                return list(r["treatments"])
    return []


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
    padas = await load_padas(db)
    entrance_points = {**ENTRANCE_POINTS, **(cfg.entrance_points or {})}
    entrance_tones = {**ENTRANCE_TONES, **(cfg.entrance_tones or {})}
    rule_cache: dict = {}

    rooms: list[RoomResult] = []
    for placed in req.rooms:
        if placed.pada:
            code = placed.pada.strip().upper()
            pd = padas.get(code)
            if pd is None:
                raise HTTPException(status_code=422, detail=f"Unknown pada {placed.pada}.")
            dir16 = pd["direction16"]
            centre = float(pd["center_deg"])
        else:
            dir16 = (placed.dir16 or "").upper()
            if dir16 not in DIRECTION_16:
                raise HTTPException(status_code=422, detail=f"Unknown direction {placed.dir16}.")
            # The centre of the zone, as the compass reads it there.
            centre = DIRECTION_16.index(dir16) * 22.5
        cat = cats.get(placed.category_slug)
        if cat is None:
            raise HTTPException(status_code=422, detail=f"Unknown room {placed.category_slug}.")
        conf_room = by_key.get(placed.key) if placed.key else None
        # A config room is read with the category the admin set for it, never
        # the one the phone sent, so an old app cannot mis-file a room.
        if conf_room and conf_room.category_slug != placed.category_slug:
            raise HTTPException(status_code=422, detail=f"{conf_room.label} has changed; reload the audit.")

        hit = await _resolve(db, placed.category_slug, centre)
        verdict = hit.verdict.value
        pada = hit.pada
        pd = padas.get(pada.code) or {}
        info = pada_info(pd) if pd else None
        z = zone_docs.get(dir16) or {}
        points = int(cfg.verdict_points.get(verdict, 50))
        effects, treatments, notes = hit.effects, hit.treatments, hit.notes
        reading, verdict_label = "rules", None

        is_entrance = (conf_room.entrance if conf_room and conf_room.entrance is not None
                       else placed.category_slug in ENTRANCE_SLUGS)
        rating = (pd.get("entrance_rating") or "").lower()
        if is_entrance and rating in entrance_tones:
            reading = "entrance"
            verdict = entrance_tones[rating]
            points = int(entrance_points.get(rating, 50))
            verdict_label = pd.get("entrance_rating_label")
            effects = challenge_points(pd.get("entrance_challenge"))
            treatments = await entrance_treatments(db, pada.code, verdict, rule_cache) if not locked else []
            notes = None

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
            points=points,
            weight=conf_room.weight if conf_room else 1,
            effects=[] if locked else effects,
            treatments=[] if locked else treatments,
            notes=None if locked else notes,
            is_configured=hit.is_configured or reading == "entrance",
            reading=reading,
            verdict_label=verdict_label,
            pada=info,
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

    pada_results: list[PadaResult] = []
    for code in PADA_ORDER:
        here = [r for r in rooms if r.pada_code == code]
        if not here:
            continue
        pada_results.append(PadaResult(
            code=code,
            dir16=here[0].dir16,
            verdict=min((r.verdict for r in here), key=ORDER.index),
            score=round(sum(r.points for r in here) / len(here)),
            rooms=[r.label for r in here],
            info=here[0].pada or PadaInfo(code=code),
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
        padas=pada_results,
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
