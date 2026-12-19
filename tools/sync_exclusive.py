"""Переносит эксклюзивные машины VICE MODS из exclusive/<slug>/ в каталог сайта.

Запуск: python tools/sync_exclusive.py   (автосборка вызывает перед sync_r2_index.py)

Структура папки:
  exclusive/<slug>/
    info.json    — название ru/en, марка/модель, версия, описание ru/en, шаги установки ru/en, категория (по умолчанию vehicles)
    1.jpg (или .png/.webp), 2.jpg… — фото машины
    <файл>.zip / .7z / .rar / .rpf — архив мода

Что делает:
  - создаёт запись id="vx-<slug>", site="vicemods", author="VICE MODS", exclusive=True в data/catalog-full.json;
  - копирует фото в img/mods/vx-<slug>/;
  - файл до 24 МБ кладёт в files/vx-<slug>/ (раздаётся с Cloudflare Pages),
    больше 24 МБ — пишет предупреждение (используй R2_PUBLIC_URL, как в sync_uploads.py).
"""
import html
import json
import os
import re
import shutil
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXCL_DIR = os.path.join(ROOT, "exclusive")
FULL = os.path.join(ROOT, "data", "catalog-full.json")
BIG = os.path.join(ROOT, "data", "exclusive-files.json")
MAX_PAGES = 24 * 1024 * 1024
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp")
MOD_EXT = (".zip", ".7z", ".rar", ".asi", ".luau", ".rpf", ".yft", ".ytd")
sys.stdout.reconfigure(encoding="utf-8")


def paragraphs(text):
    if not text:
        return ""
    if "<p" in text:
        return text
    return "".join("<p>%s</p>" % html.escape(p).replace("\n", "<br>") for p in text.split("\n\n") if p.strip())


def main():
    if not os.path.isdir(EXCL_DIR):
        print("Эксклюзивные машины: папка exclusive/ не найдена — пропускаю")
        return
    r2 = os.environ.get("R2_PUBLIC_URL", "").rstrip("/")
    if not r2 and os.path.exists(os.path.join(ROOT, "publish.json")):
        r2 = json.load(open(os.path.join(ROOT, "publish.json"), encoding="utf-8")).get("r2_public_url", "").rstrip("/")

    mods = json.load(open(FULL, encoding="utf-8"))
    others = [m for m in mods if not m.get("id", "").startswith("vx-")]
    out = []
    big = {}

    for slug in sorted(os.listdir(EXCL_DIR)):
        d = os.path.join(EXCL_DIR, slug)
        info_path = os.path.join(d, "info.json")
        if not os.path.isdir(d) or not os.path.isfile(info_path):
            continue
        clean_slug = re.sub(r"[^a-z0-9-]+", "-", slug.lower()).strip("-")
        if not clean_slug:
            continue
        info = json.load(open(info_path, encoding="utf-8"))
        mid = "vx-" + clean_slug
        img_out = os.path.join(ROOT, "img", "mods", mid)
        file_out = os.path.join(ROOT, "files", mid)

        # фото
        imgs = sorted(f for f in os.listdir(d) if f.lower().endswith(IMG_EXT))
        images = []
        if imgs:
            os.makedirs(img_out, exist_ok=True)
            for i, fname in enumerate(imgs, 1):
                ext = os.path.splitext(fname)[1].lower()
                dst = os.path.join(img_out, "%d%s" % (i, ext))
                src = os.path.join(d, fname)
                if not os.path.exists(dst) or os.path.getmtime(src) > os.path.getmtime(dst):
                    shutil.copy2(src, dst)
                images.append("img/mods/%s/%d%s" % (mid, i, ext))

        # файл мода. Архивов эксклюзивов нет в публичном репозитории (их можно скачать только с сайта),
        # поэтому автосборка на GitHub забирает архив с уже опубликованного сайта (info.json -> "file").
        mod_files = sorted(f for f in os.listdir(d) if f.lower().endswith(MOD_EXT))
        if not mod_files and info.get("file"):
            # хранилище архивов эксклюзивов (отдельный проект Pages), потом сам сайт
            for base in (os.environ.get("EXCLUSIVE_FILES_URL", "https://gta6-mods-files.pages.dev"),
                         os.environ.get("SITE_URL", "https://gta6-mods.pages.dev")):
                url = "%s/files/%s/%s" % (base.rstrip("/"), mid, urllib.parse.quote(info["file"]))
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": "vice-mods-build"})
                    with urllib.request.urlopen(req, timeout=120) as r, open(os.path.join(d, info["file"]) + ".tmp", "wb") as f:
                        shutil.copyfileobj(r, f)
                    os.replace(os.path.join(d, info["file"]) + ".tmp", os.path.join(d, info["file"]))
                    mod_files = [info["file"]]
                    print("  ↓ %s: архив взят с %s" % (mid, base))
                    break
                except Exception as e:
                    print("  ! %s: нет на %s (%s)" % (mid, base, e))
        fsize = 0
        if mod_files:
            fname = mod_files[0]
            src = os.path.join(d, fname)
            fsize = os.path.getsize(src)
            if fsize <= MAX_PAGES:
                os.makedirs(file_out, exist_ok=True)
                dst = os.path.join(file_out, fname)
                if not os.path.exists(dst) or os.path.getsize(dst) != fsize:
                    shutil.copy2(src, dst)
            elif r2:
                big[mid] = [r2 + "/" + urllib.parse.quote("%s/%s" % (mid, fname))]
            else:
                print("  ! %s: файл %.1f МБ (>24 МБ), задай R2_PUBLIC_URL" % (mid, fsize / 1048576))
        elif info.get("r2_file") and r2:
            big[mid] = [r2 + "/" + urllib.parse.quote("%s/%s" % (mid, info["r2_file"]))]

        title_en = (info.get("name_en") or info.get("name") or info.get("model") or clean_slug).strip()
        title_ru = (info.get("name_ru") or title_en).strip()
        ver = str(info.get("version") or "").strip().lstrip("v")
        if ver:
            title_en = "%s (v%s)" % (title_en, ver)
            title_ru = "%s (v%s)" % (title_ru, ver)
        desc_en = paragraphs(info.get("description_en") or info.get("description") or "")
        desc_ru = paragraphs(info.get("description_ru") or "")
        inst_en = info.get("install_en") or info.get("install") or []
        inst_ru = info.get("install_ru") or []
        if isinstance(inst_en, str):
            inst_en = [x.strip() for x in inst_en.splitlines() if x.strip()]
        if isinstance(inst_ru, str):
            inst_ru = [x.strip() for x in inst_ru.splitlines() if x.strip()]
        date = info.get("date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")

        entry = {
            "id": mid,
            "site": "vicemods",
            "exclusive": True,
            "url": "",
            "name": title_en,
            "ru": title_ru,
            "author": "VICE MODS",
            "category": info.get("category") or "vehicles",
            "cat": "GTA 6 / " + (info.get("category") or "vehicles"),
            "date": date,
            "downloads": int(info.get("downloads") or 0),
            "likes": int(info.get("likes") or 0),
            "votes": 0, "rating": 0.0, "comments": 0,
            "size": ("%.1f MB" % (fsize / 1048576)) if fsize >= 1048576 else (("%d KB" % max(1, fsize // 1024)) if fsize else info.get("size", "")),
            "short": (info.get("short_en") or info.get("description_en") or info.get("description") or "")[:220],
            "description": desc_en,
            "descriptionRu": desc_ru,
            "install": inst_en,
            "installRu": inst_ru,
            "files": [],
            "images": images,
        }
        out.append(entry)
        print("  ✓ %s — %s" % (mid, title_en))

    keep = {m["id"] for m in out}
    for folder in (os.path.join(ROOT, "img", "mods"), os.path.join(ROOT, "files")):
        if os.path.isdir(folder):
            for name in os.listdir(folder):
                if name.startswith("vx-") and name not in keep:
                    shutil.rmtree(os.path.join(folder, name), ignore_errors=True)

    mods = sorted(others + out, key=lambda m: m.get("date", ""), reverse=True)
    json.dump(mods, open(FULL, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(big, open(BIG, "w", encoding="utf-8"), ensure_ascii=False)
    print("Эксклюзивных машин: %d" % len(out))


if __name__ == "__main__":
    main()
