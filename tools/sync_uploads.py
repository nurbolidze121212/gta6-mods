"""Переносит одобренные модератором моды, загруженные посетителями, в каталог сайта.

Запуск:  python tools/sync_uploads.py   (автосборка вызывает сама)
Нужны переменные окружения:
  SITE_URL      — адрес сайта, например https://gta6-mods.pages.dev
  EXPORT_TOKEN  — тот же секрет, что в настройках Cloudflare Pages (Variables and Secrets)
Без них скрипт ничего не делает.

Что делает:
  - фото -> img/mods/vm-<id>/1.webp…, файл до 24 МБ -> files/vm-<id>/ (раздаёт CDN Cloudflare Pages, без лимита);
    файл больше 24 МБ остаётся в R2 и качается по его публичному адресу (data/uploads-files.json);
  - добавляет/обновляет записи site="vicemods" в data/catalog-full.json и убирает удалённые модератором.
"""
import html
import json
import os
import shutil
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FULL = os.path.join(ROOT, "data", "catalog-full.json")
BIG = os.path.join(ROOT, "data", "uploads-files.json")
MAX_PAGES = 24 * 1024 * 1024
sys.stdout.reconfigure(encoding="utf-8")


def req(base, token, path):
    r = urllib.request.Request(base + path, headers={"Authorization": "Bearer " + token, "User-Agent": "vice-mods-build"})
    return urllib.request.urlopen(r, timeout=120)


def paragraphs(text):
    return "".join("<p>%s</p>" % html.escape(p).replace("\n", "<br>") for p in text.split("\n\n") if p.strip())


def main():
    base, token = os.environ.get("SITE_URL", "").rstrip("/"), os.environ.get("EXPORT_TOKEN", "")
    if not base or not token:
        print("Загруженные моды: SITE_URL / EXPORT_TOKEN не заданы — пропускаю")
        return
    try:
        data = json.load(req(base, token, "/api/export"))
    except Exception as e:
        print("Загруженные моды: сервер не ответил (%s) — каталог не трогаю" % e)
        return
    r2 = (data.get("r2") or "").rstrip("/")
    mods = json.load(open(FULL, encoding="utf-8"))
    others = [m for m in mods if m.get("site") != "vicemods"]
    big, out = {}, []
    for u in data.get("mods", []):
        mid = "vm-" + u["id"]
        img_dir, file_dir = os.path.join(ROOT, "img", "mods", mid), os.path.join(ROOT, "files", mid)
        images = []
        try:
            os.makedirs(img_dir, exist_ok=True)
            for i, key in enumerate(u["imageKeys"], 1):
                ext = os.path.splitext(key)[1] or ".webp"
                path = os.path.join(img_dir, "%d%s" % (i, ext))
                if not os.path.exists(path):
                    with req(base, token, "/api/blob/" + urllib.parse.quote(key, safe="")) as r, open(path, "wb") as f:
                        shutil.copyfileobj(r, f)
                images.append("img/mods/%s/%d%s" % (mid, i, ext))
            if u["fileSize"] <= MAX_PAGES:
                os.makedirs(file_dir, exist_ok=True)
                path = os.path.join(file_dir, u["fileName"])
                if not os.path.exists(path) or os.path.getsize(path) != u["fileSize"]:
                    with req(base, token, "/api/blob/" + urllib.parse.quote(u["fileKey"], safe="")) as r, open(path + ".tmp", "wb") as f:
                        shutil.copyfileobj(r, f)
                    os.replace(path + ".tmp", path)
            elif r2:
                big[mid] = [r2 + "/" + urllib.parse.quote(u["fileKey"])]
            else:
                print("  ! %s: файл больше 24 МБ, а публичного адреса R2 нет — пропускаю" % u["title"])
                continue
        except Exception as e:
            print("  ✗ %s: %s" % (u["title"], e))
            continue
        name = u["title"] + (" (v%s)" % u["version"] if u.get("version") else "")
        desc = paragraphs(u["description"])
        out.append({
            "id": mid, "site": "vicemods", "url": "", "name": name, "ru": name, "author": u["nick"],
            "category": u["category"], "cat": "GTA 6 / " + u["category"],
            "date": datetime.fromtimestamp(u["created"] / 1000, timezone.utc).strftime("%Y-%m-%d"),
            "downloads": 0, "likes": 0, "votes": 0, "rating": 0.0, "comments": 0,
            "size": ("%.1f MB" % (u["fileSize"] / 1048576)) if u["fileSize"] >= 1048576 else ("%d KB" % max(1, u["fileSize"] // 1024)),
            "short": u["description"].replace("\n", " ")[:220],
            "description": desc, "descriptionRu": desc,
            "install": [l.strip() for l in u["install"].split("\n") if l.strip()][:20],
            "files": [], "images": images,
        })
        print("  ✓ %s — %s" % (name, u["nick"]))
    # удалённые модератором моды: убираем их фото и файлы
    keep = {m["id"] for m in out}
    for folder in (os.path.join(ROOT, "img", "mods"), os.path.join(ROOT, "files")):
        if os.path.isdir(folder):
            for d in os.listdir(folder):
                if d.startswith("vm-") and d not in keep:
                    shutil.rmtree(os.path.join(folder, d), ignore_errors=True)
    mods = sorted(others + out, key=lambda m: m.get("date", ""), reverse=True)
    json.dump(mods, open(FULL, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(big, open(BIG, "w", encoding="utf-8"), ensure_ascii=False)
    print("Загруженные моды на сайте: %d" % len(out))


if __name__ == "__main__":
    main()
