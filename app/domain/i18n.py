"""Translations of the app's data: Hindi, Bangla and Assamese.

Every piece of data the app shows is written in English — the zone documents,
the padas, the 32 entrances, the colour guide, the tips. Each English line is
translated once, and the translation is stored against that line: the app
downloads its language's translations and shows them in place of the English,
and anything not translated yet stays English. No data model has to know about
languages, and a line used in two places is translated once.

A line is found by a short key computed from its English text (cyrb53 of the
trimmed text, base 36). The app computes the same key, so the download carries
keys rather than whole English lines.

Translations come from two places. The seed files (seed_data/i18n/<lang>/*.json,
English line → translation) are loaded on every start, and never overwrite a
translation the admin has edited. The admin can edit any line, or add one for
English the seed does not cover — a tip written after the seed, say.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import UpdateOne

logger = logging.getLogger(__name__)

LANGS = ("hi", "bn", "as")
LANG_NAMES = {"hi": "Hindi", "bn": "Bangla", "as": "Assamese"}
COLL = "translations"
SEED_DIR = Path(__file__).resolve().parent.parent / "db" / "seed_data" / "i18n"

_M = 0xFFFFFFFF


def _imul(a: int, b: int) -> int:
    """JavaScript's Math.imul: 32-bit multiply, signed result."""
    r = (a * b) & _M
    return r - 0x100000000 if r & 0x80000000 else r


def _u(x: int) -> int:
    return x & _M


def cyrb53(text: str, seed: int = 0) -> int:
    """cyrb53 over UTF-16 code units, exactly as the app computes it."""
    h1 = _u(0xDEADBEEF ^ seed)
    h2 = _u(0x41C6CE57 ^ seed)
    data = text.encode("utf-16-le")
    for i in range(0, len(data), 2):
        ch = data[i] | (data[i + 1] << 8)
        h1 = _u(_imul(h1 ^ ch, 2654435761))
        h2 = _u(_imul(h2 ^ ch, 1597334677))
    h1 = _u(_imul(h1 ^ (h1 >> 16), 2246822507))
    h1 = _u(h1 ^ _u(_imul(h2 ^ (h2 >> 13), 3266489909)))
    h2 = _u(_imul(h2 ^ (h2 >> 16), 2246822507))
    h2 = _u(h2 ^ _u(_imul(h1 ^ (h1 >> 13), 3266489909)))
    return 4294967296 * (2097151 & h2) + h1


def _b36(n: int) -> str:
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = ""
    while True:
        n, r = divmod(n, 36)
        out = digits[r] + out
        if not n:
            return out


def normalize(text: str) -> str:
    return text.strip()


def text_key(text: str) -> str:
    return _b36(cyrb53(normalize(text)))


# ---- What counts as words to translate ------------------------------------------

# Keys whose values are codes, links or colours, never words.
SKIP_KEYS = {
    "id", "_id", "code", "slug", "key", "category_slug", "pada_code", "verdict", "tone", "icon", "icon_key",
    "hex", "color", "colour", "image", "image_url", "icon_url", "url", "link", "emoji", "direction16",
    "direction8", "rating", "entrance_rating", "entrance_rating_color", "lang", "language", "planets",
    "elements", "gunas", "created_at", "updated_at", "is_active", "order", "index", "feature", "features",
    "currency", "interval", "platform", "store_url", "deep_link", "share_url", "hi",
}
_CODE = re.compile(r"^(\d{4}-\d{2}-\d{2}T[\d:.]+Z?|#[0-9a-fA-F]{3,8}|https?://\S+|[A-Z]{1,3}\d{0,2}|[a-z0-9]+([-_][a-z0-9]+)+|\d[\d.,:%°\s-]*)$")


def is_words(text: str) -> bool:
    """Whether a string is something a reader reads, rather than a code."""
    t = text.strip()
    return bool(t) and any(c.isalpha() for c in t) and not _CODE.match(t) and len(t) > 1


def walk_strings(value: Any, key: str | None = None) -> Iterable[str]:
    """Every readable string in a document, skipping code-valued keys."""
    if key in SKIP_KEYS:
        return
    if isinstance(value, str):
        if is_words(value):
            yield normalize(value)
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from walk_strings(v, k)
    elif isinstance(value, list):
        for v in value:
            yield from walk_strings(v, key)


# ---- Seeding ---------------------------------------------------------------------

async def ensure_indexes(db: AsyncIOMotorDatabase) -> None:
    await db[COLL].create_index([("lang", 1), ("key", 1)], unique=True)
    await db[COLL].create_index([("lang", 1), ("updated_at", -1)])


async def seed_translations(db: AsyncIOMotorDatabase) -> None:
    """Load every seed file whose contents changed since it was last loaded."""
    if not SEED_DIR.exists():
        return
    await ensure_indexes(db)
    meta = await db.meta.find_one({"_id": "i18n_seed"}) or {}
    digests: dict[str, str] = dict(meta.get("files", {}))
    changed = False
    for lang in LANGS:
        for path in sorted((SEED_DIR / lang).glob("*.json")):
            raw = path.read_bytes()
            digest = hashlib.sha1(raw).hexdigest()
            name = f"{lang}/{path.name}"
            if digests.get(name) == digest:
                continue
            try:
                pairs: dict[str, str] = json.loads(raw)
            except ValueError as exc:
                logger.error("i18n seed %s is not valid JSON: %s", name, exc)
                continue
            now = datetime.now(timezone.utc)
            ops = []
            for src, text in pairs.items():
                if not isinstance(text, str) or not text.strip() or not is_words(src):
                    continue
                key = text_key(src)
                ops.append(UpdateOne(
                    # An admin's own wording is never replaced by the seed.
                    {"lang": lang, "key": key, "origin": {"$ne": "admin"}},
                    {"$set": {"src": normalize(src), "text": text.strip(), "corpus": path.stem,
                              "origin": "seed", "updated_at": now},
                     "$setOnInsert": {"lang": lang, "key": key}},
                    upsert=True,
                ))
            for i in range(0, len(ops), 1000):
                try:
                    await db[COLL].bulk_write(ops[i:i + 1000], ordered=False)
                except Exception as exc:  # duplicate-key on admin rows is expected
                    if "E11000" not in str(exc):
                        raise
            digests[name] = digest
            changed = True
            logger.info("i18n seed %s: %d lines", name, len(ops))
    if changed:
        await db.meta.update_one({"_id": "i18n_seed"}, {"$set": {"files": digests}}, upsert=True)


async def version(db: AsyncIOMotorDatabase, lang: str) -> str:
    doc = await db[COLL].find_one({"lang": lang}, {"updated_at": 1}, sort=[("updated_at", -1)])
    count = await db[COLL].count_documents({"lang": lang})
    stamp = doc["updated_at"].isoformat() if doc else "0"
    return f"{count}:{stamp}"


async def strings(db: AsyncIOMotorDatabase, lang: str) -> dict[str, str]:
    cursor = db[COLL].find({"lang": lang}, {"key": 1, "text": 1, "_id": 0})
    return {d["key"]: d["text"] async for d in cursor}


# ---- What the app shows, for the admin's "not translated yet" list ----------------

# Collections whose readable strings the app shows, and the fields to read.
# (The rules are listed from source/rules.json instead: the app shows only the
# readings of the few categories that have no zone document.)
SOURCE_COLLECTIONS = (
    "categories", "padas", "zone_significance", "colour_guide", "colour_guide_info", "tips", "audit_config",
)
SOURCE_FILES_DIR = SEED_DIR / "source"


async def source_lines(db: AsyncIOMotorDatabase) -> dict[str, tuple[str, str]]:
    """Every English line the app may show: key → (line, where it is from)."""
    out: dict[str, tuple[str, str]] = {}
    for coll in SOURCE_COLLECTIONS:
        async for doc in db[coll].find({}):
            for s in walk_strings(doc):
                out.setdefault(text_key(s), (s, coll))
    # The app's own documents (zone analysis, the 32 entrances …), exported by
    # the app's i18n script into source/<corpus>.json as a list of lines.
    if SOURCE_FILES_DIR.exists():
        for path in sorted(SOURCE_FILES_DIR.glob("*.json")):
            try:
                for s in json.loads(path.read_text()):
                    if isinstance(s, str) and is_words(s):
                        out.setdefault(text_key(s), (normalize(s), path.stem))
            except ValueError:
                logger.error("i18n source %s is not valid JSON", path.name)
    return out
