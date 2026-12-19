"""Источник: allgta6mods.com — каталог модов GTA 6, у каждого ссылка на GitHub автора.

Запуск:  python tools/source_allgta6mods.py
Добавляет в data/catalog-full.json моды, которых ещё нет (сверка по репозиторию GitHub и названию).
Потом нужен tools/github_releases.py (прямые файлы) и tools/build_site.py.
"""
import datetime
import html
import importlib.util
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FULL = os.path.join(ROOT, "data", "catalog-full.json")
BASE = "https://allgta6mods.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
sys.stdout.reconfigure(encoding="utf-8")

spec = importlib.util.spec_from_file_location("uc", os.path.join(ROOT, "tools", "update_catalog.py"))
uc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(uc)


def get(url, binary=False):
    for n in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                d = r.read()
                return d if binary else d.decode("utf-8", "ignore")
        except Exception:
            if n == 2:
                raise
            time.sleep(2 + 3 * n)


def repo_of(url):
    m = re.search(r"github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)", url or "")
    return re.sub(r"\.git$", "", m.group(1)).lower() if m else ""


def parse(slug, page):
    ld = {}
    for blob in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        try:
            j = json.loads(blob)
        except Exception:
            continue
        for it in (j if isinstance(j, list) else j.get("@graph", [j])):
            if isinstance(it, dict) and it.get("downloadUrl"):
                ld = it
    if not ld:
        return None
    crumbs = re.search(r'<a href="/category/[^"]+/">([^<]+)</a>', page)
    cat = html.unescape(crumbs.group(1)) if crumbs else ""
    spec_rows = dict((text(k), text(v)) for k, v in re.findall(r'<div class="row"><span>(.*?)</span><span class="v">(.*?)</span></div>', page, re.S))
    art = re.search(r'<article class="prose">(.*?)(?:<section class="faq">|</article>)', page, re.S)
    desc = uc.clean_html(art.group(1)) if art else ""
    desc = re.sub(r"<p[^>]*>Feature list from the creator's README\.</p>", "", desc)
    plat = " ".join(re.findall(r'class="chip [^"]*">([^<]+)<', page))
    dls = re.sub(r"\D", "", spec_rows.get("Downloads", "")) or "0"
    stars = re.sub(r"\D", "", spec_rows.get("GitHub stars", "")) or "0"
    author = (ld.get("author") or {}).get("name", "")
    return {
        "id": "ag-" + slug[:40],
        "site": "allgta6mods",
        "url": BASE + "/mod/%s/" % slug,
        "name": html.unescape(ld.get("name", "")).strip(),
        "author": author,
        "authorSite": "https://github.com/" + repo_of(ld.get("downloadUrl")) if repo_of(ld.get("downloadUrl")) else "",
        "cat": "GTA 6 / " + cat,
        "category": uc.category(cat, ld.get("name", "")),
        "date": (ld.get("dateModified") or ld.get("datePublished") or "")[:10],
        "downloads": int(dls),
        "likes": int(stars),
        "votes": 0, "rating": 0.0, "comments": 0,
        "size": spec_rows.get("Size", ""),
        "short": html.unescape(ld.get("description", ""))[:220] + (" · " + plat if plat else ""),
        "description": desc,
        "files": [],
        "requires": spec_rows.get("Requires", ""),
        "image_src": (BASE + ld["image"]) if str(ld.get("image", "")).startswith("/") else ld.get("image", ""),
        "repo": repo_of(ld.get("downloadUrl")),
    }


def text(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def main():
    mods = json.load(open(FULL, encoding="utf-8"))
    have_repo = set()
    have_name = set()
    for m in mods:
        for r in [repo_of(m.get("authorSite"))] + [repo_of(u) for u in re.findall(r"https?://github\.com/[^\s\"'<]+", m.get("descriptionRu", "") + m.get("description", ""))]:
            if r:
                have_repo.add(r)
        if (m.get("gh") or {}).get("repo"):
            have_repo.add(m["gh"]["repo"].lower())
        have_name.add(uc.norm(m["name"]))
        if m.get("ru"):
            have_name.add(uc.norm(m["ru"]))
    old_ag = {m["id"]: m for m in mods if m.get("site") == "allgta6mods"}

    listing = get(BASE + "/mods/")
    slugs = sorted(set(re.findall(r'href="(?:https://allgta6mods\.com)?/mod/([a-z0-9-]+)/?"', listing)))
    print("allgta6mods: %d модов в списке" % len(slugs))
    # частые запуски: страницы новых модов — сразу, уже известные обновляем не чаще раза в сутки (метка agChecked)
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None, microsecond=0)

    def fresh(m):
        try:
            return (now - datetime.datetime.fromisoformat(m.get("agChecked", ""))).total_seconds() < 23 * 3600
        except ValueError:
            return False

    new = []
    keep = [old_ag[k] for k in ("ag-" + s[:40] for s in slugs) if k in old_ag and fresh(old_ag[k])]
    kept = {m["id"] for m in keep}
    todo = [s for s in slugs if "ag-" + s[:40] not in kept]
    print("Открываю страницы: %d (новые и не обновлявшиеся сутки), без изменений: %d" % (len(todo), len(keep)))

    def work(slug):
        try:
            d = parse(slug, get(BASE + "/mod/%s/" % slug))
        except Exception as e:
            print("  ✗", slug, e)
            if "ag-" + slug[:40] in old_ag:
                new.append(old_ag["ag-" + slug[:40]])  # сайт не ответил — оставляем как было
            return
        if not d or uc.ADULT.search(d["name"] + " " + d["cat"]):
            return
        if d["id"] not in old_ag and (d["repo"] in have_repo or uc.norm(d["name"]) in have_name):
            return
        if d["repo"] and not (old_ag.get(d["id"], {}).get("gh") or {}).get("main"):
            # файла ещё нет: если репозиторий удалён (404), мод в каталог не берём — скачать его неоткуда
            try:
                urllib.request.urlopen(urllib.request.Request("https://github.com/" + d["repo"], method="HEAD", headers={"User-Agent": UA}), timeout=30)
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    print("  ✗ репозиторий удалён:", d["repo"])
                    return
            except Exception:
                pass
        folder = os.path.join(ROOT, "img", "mods", d["id"])
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "1.webp")
        d["images"] = []
        if d["image_src"]:
            try:
                if not os.path.exists(path):
                    open(path, "wb").write(get(d["image_src"], True))
                d["images"] = ["img/mods/%s/1.webp" % d["id"]]
            except Exception:
                pass
        if not d["images"] and d["repo"]:
            # нет скриншота на сайте — превью репозитория с GitHub
            try:
                from PIL import Image
                tmp = path + ".png"
                open(tmp, "wb").write(get("https://opengraph.githubassets.com/1/" + d["repo"], True))
                with Image.open(tmp) as im:
                    im.convert("RGB").save(path, "WEBP", quality=82)
                os.remove(tmp)
                d["images"] = ["img/mods/%s/1.webp" % d["id"]]
            except Exception:
                pass
        for k in ("gh", "ghChecked", "readmeChecked"):
            if old_ag.get(d["id"], {}).get(k):
                d[k] = old_ag[d["id"]][k]
        if old_ag.get(d["id"], {}).get("readmeChecked") and old_ag[d["id"]].get("images"):
            d["images"] = old_ag[d["id"]]["images"]  # скриншоты из README (tools/readme_images.py) не затираем
        d["agChecked"] = now.isoformat()
        new.append(d)
        time.sleep(0.3)

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(work, todo))
    added = sum(1 for m in new if m["id"] not in old_ag)
    new += keep
    mods = [m for m in mods if m.get("site") != "allgta6mods"] + new
    mods.sort(key=lambda m: m.get("date", ""), reverse=True)
    json.dump(mods, open(FULL, "w", encoding="utf-8"), ensure_ascii=False)
    print("Новых модов из allgta6mods: %d (всего с allgta6mods: %d). Всего в каталоге: %d" % (added, len(new), len(mods)))


if __name__ == "__main__":
    main()
