"""Lists the English lines the live API serves, for translation.

Fetches the public endpoints (config, zone significance, colour guide, tips,
audit config, and the placement readings of the categories the app has no
document for) and writes each one's readable lines to
app/db/seed_data/i18n/source/<corpus>.json, the same way the app's own
documents are listed (the app's scripts/i18n-export.mjs).

    python scripts/i18n_export_api.py [https://…/api] [slug,slug…]
"""

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.domain.i18n import walk_strings  # noqa: E402

BASE = sys.argv[1] if len(sys.argv) > 1 else "https://newmericcompass-backend.onrender.com/api"
OUT = ROOT / "app/db/seed_data/i18n/source"
OUT.mkdir(parents=True, exist_ok=True)


def get(path: str):
    with urllib.request.urlopen(BASE + path, timeout=120) as r:
        return json.load(r)


def write(corpus: str, data) -> None:
    lines = list(dict.fromkeys(walk_strings(data)))
    (OUT / f"{corpus}.json").write_text(json.dumps(lines, ensure_ascii=False, indent=1) + "\n")
    print(corpus, len(lines), "lines,", sum(map(len, lines)), "chars")


cfg = get("/config")
write("categories", cfg.get("categories", []))
write("padas", cfg.get("padas", []))
write("app_config", {k: v for k, v in cfg.items() if k not in ("categories", "padas", "day_protocols", "festival", "compass")})
zones = get("/zone-significance")
# Hindi is the document's own; only the English is translated.
write("zone_significance", [{k: v for k, v in z.items() if k != "hi"} for z in zones])
write("colour_guide", get("/colour-guide"))
write("tips", get("/tips"))
write("audit_config", get("/audit/config"))

# Readings the app shows from the rules: categories with no zone document.
slugs = (sys.argv[2].split(",") if len(sys.argv) > 2 else ["main-entrance", "water-tank"])
readings = []
for slug in slugs:
    for i in range(32):
        try:
            readings.append(get(f"/vastu/lookup?category={slug}&degree={i * 11.25:.2f}"))
        except Exception as exc:  # a category the server does not know
            print("skip", slug, exc)
            break
write("rules", [{k: r.get(k) for k in ("effects", "treatments", "notes")} for r in readings])
