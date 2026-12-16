"""Give one user free access to a feature, as the admin Access page does.

Usage (from the backend folder):
    .venv/bin/python -m scripts.grant_access <email> <feature> [days] [quota]

    feature: audit, audit_credits, submissions, analysis, nexus,
             vastu_analysis, ai_assistant
    days:    leave out (or "-") for lifetime
    quota:   leave out (or "-") for unlimited

The database address is taken from MONGODB_URL (or the backend's .env); when
neither has it, the script asks for it without echoing, so it never lands in
the shell history.
"""

import asyncio
import getpass
import os
import sys

from motor.motor_asyncio import AsyncIOMotorClient

from app.domain import billing as bl


def _num(arg: str | None) -> int | None:
    return None if arg in (None, "-", "") else int(arg)


async def main() -> None:
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    email, feature = sys.argv[1], sys.argv[2]
    days = _num(sys.argv[3] if len(sys.argv) > 3 else None)
    quota = _num(sys.argv[4] if len(sys.argv) > 4 else None)
    if feature not in bl.ALL_FEATURES:
        sys.exit(f"Unknown feature {feature!r}. One of: {', '.join(sorted(bl.ALL_FEATURES))}")

    url = os.environ.get("MONGODB_URL")
    if not url:
        try:
            from app.core.config import settings
            url = settings.MONGODB_URL if "127.0.0.1" not in settings.MONGODB_URL and "localhost" not in settings.MONGODB_URL else None
        except Exception:
            url = None
    url = url or getpass.getpass("MongoDB URL (hidden): ").strip()
    name = os.environ.get("DATABASE_NAME", "newmericcompass")

    client = AsyncIOMotorClient(url)
    try:
        doc = await bl.grant(
            client[name], email=email, feature=feature, source="admin",
            plan_name="Granted by admin", duration_days=days, submission_quota=quota,
            note="Granted from scripts/grant_access.py",
        )
    finally:
        client.close()
    expiry = doc.get("expires_at") or "never (lifetime)"
    left = "unlimited" if doc.get("submission_quota") is None else doc.get("submission_quota")
    print(f"Granted {feature} to {doc['user_email']} — expires: {expiry}, quota: {left}")


if __name__ == "__main__":
    asyncio.run(main())
