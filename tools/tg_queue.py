"""Очередь постов для Telegram-канала (tg-bot/): python tools/tg_queue.py [сколько] > queue.sql
Берёт с живого сайта проверенные антивирусом моды с картинкой и русским описанием, которых ещё не было в канале; популярные первыми.
Залить: npx wrangler d1 execute vice-mods-stats --remote --file queue.sql"""
import glob
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://gta6-mods.pages.dev"
ICON = {"trainer": "🕹", "vehicles": "🚗", "characters": "🧍", "graphics": "🌅", "sound": "📻", "tools": "🛠", "maps": "🗺", "weapons": "🔫",
        "gameplay": "🎮", "saves": "💾", "loader": "⚙️", "scripts": "⚡"}
cyr = re.compile("[а-яё]", re.I)


def short(s, n=420):
    """Целые предложения, не длиннее n."""
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) <= n:
        return s
    cut = s[:n]
    i = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return cut[:i + 1] if i > 80 else cut.rsplit(" ", 1)[0] + "…"


def post(m, text):
    return "%s %s\n\n%s\n\n⬇️ Скачать: %s/ru/mod/%s/\n👤 Автор: %s\n✅ Проверен антивирусом\n\nБольше модов: @vicemods_gta6" % (
        ICON.get(m.get("category"), "🎮"), m["ru"], short(text), SITE, m["id"], m.get("author") or "—")


def pick(live, full, done, n):
    out = []
    for m in sorted(live, key=lambda m: -(m.get("downloads") or 0)):
        text = full.get(m["id"], {}).get("shortRu") or m.get("shortRu") or ""
        if m.get("av") == 1 and not m.get("adult") and m.get("im") and m["id"] not in done and cyr.search(m.get("ru") or "") and cyr.search(text):
            out.append((m["id"], "%s/img/mods/%s/%s" % (SITE, m["id"], m["im"][0]), post(m, text)))
    return out[:n]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    req = urllib.request.Request(SITE + "/js/catalog.js", headers={"User-Agent": "Mozilla/5.0"})
    live = json.JSONDecoder().raw_decode(urllib.request.urlopen(req, timeout=60).read().decode("utf-8").split("window.CATALOG=", 1)[1])[0]
    full = {m["id"]: m for m in json.load(open(os.path.join(ROOT, "data", "catalog-full.json"), encoding="utf-8"))}
    done = {p["slug"] for f in glob.glob(os.path.join(ROOT, "tools", "tg-posts*.json")) for p in json.load(open(f, encoding="utf-8"))}
    q = lambda s: "'" + s.replace("'", "''") + "'"
    print("CREATE TABLE IF NOT EXISTS tg_queue (pos INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE, photo TEXT NOT NULL, caption TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'wait', at TEXT);")
    for row in pick(live, full, done, int(sys.argv[1]) if len(sys.argv) > 1 else 300):
        print("INSERT OR IGNORE INTO tg_queue (id, photo, caption) VALUES (%s);" % ", ".join(map(q, row)))
