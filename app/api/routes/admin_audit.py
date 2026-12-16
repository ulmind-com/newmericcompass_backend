"""Admin: the N5 Vastu Audit's settings, and every report generated.

The settings are one document, saved whole: property types, the rooms each
one lists, verdict points, score bands and the text around them. Rooms point
at categories, so a room can only be read by rules that exist.
"""

import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.database import get_database
from app.core.security import TokenData, get_current_active_admin
from app.domain import audit as au
from app.schemas.audit import AuditConfig, AuditReport, PaginatedAuditReports
from app.schemas.common import now_utc

router = APIRouter()


@router.get("/config", response_model=AuditConfig, summary="The audit's settings")
async def get_config(
    _: TokenData = Depends(get_current_active_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await au.load_config(db)


@router.put("/config", response_model=AuditConfig, summary="Save the audit's settings")
async def save_config(
    payload: AuditConfig,
    _: TokenData = Depends(get_current_active_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    keys = [p.key for p in payload.property_types]
    if len(keys) != len(set(keys)):
        raise HTTPException(status_code=422, detail="Two property types share a key.")
    known = {c["slug"] for c in await db.categories.find({}, {"slug": 1}).to_list(length=500)}
    for p in payload.property_types:
        room_keys = [r.key for r in p.rooms]
        if len(room_keys) != len(set(room_keys)):
            raise HTTPException(status_code=422, detail=f"Two rooms in {p.name} share a key.")
        missing = [r.label for r in p.rooms if r.category_slug not in known]
        if missing:
            raise HTTPException(status_code=422, detail=f"{p.name}: no such category for {', '.join(missing)}.")
    if not payload.bands:
        raise HTTPException(status_code=422, detail="At least one score band is needed.")

    await db[au.CONFIG].update_one(
        {"_id": au.CONFIG_ID},
        {"$set": {**payload.model_dump(), "updated_at": now_utc()}},
        upsert=True,
    )
    return await au.load_config(db)


@router.get("/reports", response_model=PaginatedAuditReports, summary="Every audit report generated")
async def list_reports(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    q: Optional[str] = None,
    property_type: Optional[str] = None,
    _: TokenData = Depends(get_current_active_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    query: dict = {}
    if property_type:
        query["property_type"] = property_type
    if q and q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        query["$or"] = [{"user_email": rx}, {"user_name": rx}, {"property_name": rx}, {"owner_name": rx}]
    total = await db[au.REPORTS].count_documents(query)
    rows = await (db[au.REPORTS].find(query).sort("created_at", -1)
                  .skip((page - 1) * limit).limit(limit).to_list(length=limit))
    return {"items": [au.summary(r) for r in rows], "total": total, "page": page, "limit": limit}


@router.get("/reports/{report_id}", response_model=AuditReport, summary="One report in full")
async def get_report(
    report_id: str,
    _: TokenData = Depends(get_current_active_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    oid = au.as_oid(report_id)
    doc = await db[au.REPORTS].find_one({"_id": oid}) if oid else None
    if not doc:
        raise HTTPException(status_code=404, detail="Report not found.")
    return au.full(doc)


@router.delete("/reports/{report_id}", status_code=204, summary="Delete a report")
async def delete_report(
    report_id: str,
    _: TokenData = Depends(get_current_active_admin),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    oid = au.as_oid(report_id)
    res = await db[au.REPORTS].delete_one({"_id": oid}) if oid else None
    if not res or not res.deleted_count:
        raise HTTPException(status_code=404, detail="Report not found.")
    return Response(status_code=204)
