"""Public: the N5 Vastu Audit.

Anyone may set an audit up and see its score — that is the preview, and it
costs nothing. Generating the report is what is sold: it needs either the
unlimited plan (`audit`) or a report from a pack (`audit_credits`) — unless
the admin has made it free — it is charged once, and it is kept so the user can open it and download its PDF
again without paying twice.
"""

from fastapi import APIRouter, Depends, HTTPException, Response
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.database import get_database
from app.core.security import TokenData, get_current_user
from app.domain import audit as au
from app.domain import billing as bl
from app.schemas.audit import (
    AuditConfig,
    AuditReport,
    AuditReportSummary,
    AuditRequest,
    AuditResult,
)
from app.schemas.billing import Feature
from app.schemas.common import now_utc

router = APIRouter()


@router.get("/config", response_model=AuditConfig, summary="What an audit asks for")
async def audit_config(db: AsyncIOMotorDatabase = Depends(get_database)):
    cfg = await au.load_config(db)
    cfg.property_types = sorted(
        [p.model_copy(update={"rooms": [r for r in p.rooms if r.is_active]})
         for p in cfg.property_types if p.is_active],
        key=lambda p: p.order,
    )
    # The app needs only "is it free today"; a lapsed date reads as off.
    cfg.free_access = au.is_free(cfg)
    return cfg


@router.post("/preview", response_model=AuditResult, summary="Score an audit without the report")
async def preview(payload: AuditRequest, db: AsyncIOMotorDatabase = Depends(get_database)):
    return await au.run_audit(db, payload, locked=True)


async def _charge(db: AsyncIOMotorDatabase, email: str) -> None:
    """The unlimited plan first; a report from a pack only when there is none."""
    unlimited = bl.access_from(await bl.get_entitlement(db, email, Feature.AUDIT), Feature.AUDIT)
    if unlimited.allowed and await bl.consume(db, email, Feature.AUDIT):
        return
    credits = bl.access_from(await bl.get_entitlement(db, email, Feature.AUDIT_CREDITS), Feature.AUDIT_CREDITS)
    if credits.allowed and await bl.consume(db, email, Feature.AUDIT_CREDITS):
        return
    reason = (
        "quota_exhausted" if credits.reason == "quota_exhausted"
        else "expired" if unlimited.reason == "expired"
        else "not_purchased"
    )
    raise HTTPException(status_code=402, detail={
        "reason": reason,
        "feature": Feature.AUDIT.value,
        "message": (
            "All the reports in your pack are used." if reason == "quota_exhausted"
            else "Your audit plan has ended." if reason == "expired"
            else "A plan is needed to generate the audit report."
        ),
    })


@router.post("/reports", response_model=AuditReport, status_code=201, summary="Generate an audit report")
async def create_report(
    payload: AuditRequest,
    current: TokenData = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    email = bl.normalize_email(current.email)
    # Read first: a request that cannot be audited must not cost a report.
    result = await au.run_audit(db, payload, locked=False)
    free = au.is_free(await au.load_config(db))
    if not free:
        await _charge(db, email)

    user = await db.users.find_one({"email": email}, {"name": 1})
    doc = {
        **result.model_dump(),
        "user_email": email,
        "user_name": (user or {}).get("name"),
        "language": payload.language,
        "free": free,
        "created_at": now_utc(),
    }
    inserted = await db[au.REPORTS].insert_one(doc)
    doc["_id"] = inserted.inserted_id
    return au.full(doc)


@router.get("/reports", response_model=list[AuditReportSummary], summary="This user's audit reports")
async def my_reports(
    current: TokenData = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    email = bl.normalize_email(current.email)
    rows = await db[au.REPORTS].find({"user_email": email}).sort("created_at", -1).to_list(length=200)
    return [au.summary(r) for r in rows]


@router.get("/reports/{report_id}", response_model=AuditReport, summary="One of this user's reports")
async def my_report(
    report_id: str,
    current: TokenData = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    oid = au.as_oid(report_id)
    doc = await db[au.REPORTS].find_one({"_id": oid, "user_email": bl.normalize_email(current.email)}) if oid else None
    if not doc:
        raise HTTPException(status_code=404, detail="Report not found.")
    return au.full(doc)


@router.delete("/reports/{report_id}", status_code=204, summary="Remove one of this user's reports")
async def delete_my_report(
    report_id: str,
    current: TokenData = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    oid = au.as_oid(report_id)
    res = await db[au.REPORTS].delete_one({"_id": oid, "user_email": bl.normalize_email(current.email)}) if oid else None
    if not res or not res.deleted_count:
        raise HTTPException(status_code=404, detail="Report not found.")
    return Response(status_code=204)
