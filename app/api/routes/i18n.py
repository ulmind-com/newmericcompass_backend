"""Translations of the app's data: the app's download, and the admin's editor."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

from app.core.database import get_database
from app.core.security import TokenData, get_current_admin
from app.domain import i18n
from app.schemas.common import now_utc

router = APIRouter()
admin_router = APIRouter()


def _lang(lang: str) -> str:
    if lang not in i18n.LANGS:
        raise HTTPException(status_code=404, detail="Unknown language")
    return lang


# ---- App ---------------------------------------------------------------------------

@router.get("/{lang}/version", summary="Has this language's translation set changed?")
async def lang_version(lang: str, db: AsyncIOMotorDatabase = Depends(get_database)):
    return {"lang": _lang(lang), "version": await i18n.version(db, lang)}


@router.get("/{lang}", summary="Every translated line of one language, by key")
async def lang_strings(lang: str, db: AsyncIOMotorDatabase = Depends(get_database)):
    _lang(lang)
    return {"lang": lang, "version": await i18n.version(db, lang), "strings": await i18n.strings(db, lang)}


# ---- Admin -------------------------------------------------------------------------

class TranslationIn(BaseModel):
    src: str = Field(min_length=1, max_length=20000)
    text: str = Field(default="", max_length=40000)


@admin_router.get("/summary")
async def summary(db: AsyncIOMotorDatabase = Depends(get_database), _: TokenData = Depends(get_current_admin)):
    """How much of what the app shows is translated, per language."""
    lines = await i18n.source_lines(db)
    out = []
    for lang in i18n.LANGS:
        have = {d["key"] async for d in db[i18n.COLL].find({"lang": lang}, {"key": 1})}
        out.append({"lang": lang, "name": i18n.LANG_NAMES[lang], "total": len(lines),
                    "translated": sum(1 for k in lines if k in have), "stored": len(have)})
    return out


@admin_router.get("/")
async def list_lines(
    lang: str,
    q: Optional[str] = None,
    status: str = Query("all", pattern="^(all|missing|translated|edited)$"),
    corpus: Optional[str] = None,
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    db: AsyncIOMotorDatabase = Depends(get_database),
    _: TokenData = Depends(get_current_admin),
):
    """The English lines the app shows, each with its translation (if any)."""
    _lang(lang)
    lines = await i18n.source_lines(db)
    stored = {d["key"]: d async for d in db[i18n.COLL].find({"lang": lang})}
    # Lines translated by the admin that no longer appear anywhere still list.
    for k, d in stored.items():
        lines.setdefault(k, (d.get("src", ""), d.get("corpus") or "other"))
    rows = []
    needle = (q or "").strip().lower()
    for key, (src, where) in lines.items():
        d = stored.get(key)
        if status == "missing" and d:
            continue
        if status == "translated" and not d:
            continue
        if status == "edited" and not (d and d.get("origin") == "admin"):
            continue
        if corpus and where != corpus:
            continue
        if needle and needle not in src.lower() and not (d and needle in d.get("text", "").lower()):
            continue
        rows.append({"key": key, "src": src, "corpus": where, "text": d.get("text") if d else None,
                     "origin": d.get("origin") if d else None})
    rows.sort(key=lambda r: (r["corpus"], r["src"]))
    start = (page - 1) * size
    return {"total": len(rows), "page": page, "size": size,
            "corpora": sorted({w for _, w in lines.values()}), "items": rows[start:start + size]}


@admin_router.put("/{lang}")
async def save_line(
    lang: str, payload: TranslationIn,
    db: AsyncIOMotorDatabase = Depends(get_database), _: TokenData = Depends(get_current_admin),
):
    """Set (or, with an empty text, remove) the translation of one English line."""
    _lang(lang)
    if not i18n.is_words(payload.src):
        raise HTTPException(status_code=422, detail="Nothing to translate in that line.")
    key = i18n.text_key(payload.src)
    if not payload.text.strip():
        await db[i18n.COLL].delete_one({"lang": lang, "key": key})
        return {"key": key, "text": None}
    await db[i18n.COLL].update_one(
        {"lang": lang, "key": key},
        {"$set": {"src": i18n.normalize(payload.src), "text": payload.text.strip(), "origin": "admin",
                  "updated_at": now_utc()},
         "$setOnInsert": {"lang": lang, "key": key, "corpus": "admin"}},
        upsert=True,
    )
    return {"key": key, "text": payload.text.strip()}
