import os

from fastapi import APIRouter

from app.api.routes import (
    admin_applinks,
    admin_audit,
    admin_billing,
    admin_categories,
    admin_colour_guide,
    admin_days,
    admin_festivals,
    admin_dashboard,
    admin_padas,
    admin_rules,
    admin_submissions,
    admin_suggestions,
    admin_tips,
    admin_uploads,
    admin_zone_significance,
    ai,
    audit,
    i18n,
    auth,
    billing,
    public,
    push,
    submissions,
    suggestions,
    uploads,
    users,
    vastu,
)

api_router = APIRouter()

# ---- Public (app-facing) ----
api_router.include_router(public.router, tags=["Public"])
api_router.include_router(vastu.router, prefix="/vastu", tags=["Vastu Engine"])
api_router.include_router(submissions.router, prefix="/submissions", tags=["Submissions"])
api_router.include_router(suggestions.router, prefix="/suggestions", tags=["Suggestions"])
api_router.include_router(uploads.router, prefix="/uploads", tags=["Uploads"])
api_router.include_router(push.router, prefix="/push", tags=["Push"])
api_router.include_router(billing.router, prefix="/billing", tags=["Billing"])
api_router.include_router(ai.router, prefix="/ai", tags=["Assistant"])
api_router.include_router(audit.router, prefix="/audit", tags=["Vastu Audit"])
api_router.include_router(i18n.router, prefix="/i18n", tags=["Translations"])

# ---- Auth ----
api_router.include_router(auth.router, prefix="/auth", tags=["Admin Auth"])
api_router.include_router(users.router, prefix="/users", tags=["App Users"])

# ---- Admin ----
api_router.include_router(admin_dashboard.router, prefix="/admin", tags=["Admin Dashboard"])
api_router.include_router(i18n.admin_router, prefix="/admin/i18n", tags=["Admin Translations"])
api_router.include_router(admin_applinks.router, prefix="/admin/app", tags=["Admin App Links"])
api_router.include_router(admin_billing.router, prefix="/admin/billing", tags=["Admin Billing"])
api_router.include_router(admin_categories.router, prefix="/admin/categories", tags=["Admin Categories"])
api_router.include_router(admin_days.router, prefix="/admin/days", tags=["Admin Day Protocols"])
api_router.include_router(admin_festivals.router, prefix="/admin/festivals", tags=["Admin Festivals"])
api_router.include_router(admin_padas.router, prefix="/admin/padas", tags=["Admin Padas"])
api_router.include_router(admin_rules.router, prefix="/admin/rules", tags=["Admin Rules"])
api_router.include_router(admin_submissions.router, prefix="/admin/submissions", tags=["Admin Submissions"])
api_router.include_router(admin_tips.router, prefix="/admin/tips", tags=["Admin Tips"])
api_router.include_router(admin_uploads.router, prefix="/admin/uploads", tags=["Admin Uploads"])
api_router.include_router(admin_zone_significance.router, prefix="/admin/zone-significance", tags=["Admin Zone Significance"])
api_router.include_router(admin_colour_guide.router, prefix="/admin/colour-guide", tags=["Admin Colour Guide"])
api_router.include_router(admin_suggestions.router, prefix="/admin/suggestions", tags=["Admin Suggestions"])
api_router.include_router(admin_audit.router, prefix="/admin/audit", tags=["Admin Vastu Audit"])


@api_router.get("/health")
async def health_check():
    # Which commit is actually serving. Render says what it deployed; this says
    # what is running, and the two have been seen to disagree.
    return {"status": "ok", "commit": (os.environ.get("RENDER_GIT_COMMIT") or "unknown")[:7]}
