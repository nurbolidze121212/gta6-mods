"""Находит прямые ссылки на файлы GitHub-релизов для модов из каталога.

Запуск:  python tools/github_releases.py   (вызывается и из update_catalog.py)
Пишет в data/catalog-full.json поле "gh": {repo, tag, date, assets:[{name,url,size}], main}
Кнопка «Скачать» на сайте качает gh.main сразу, без перехода на другие сайты.
"""
import datetime
import json
import os
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
sys.stdout.reconfigure(encoding="utf-8")
SKIP_ASSET = re.compile(r"sha256|sha1|md5|checksum|\.sig$|\.asc$|\.txt$|\.json$|\.pdb$|symbols|source code"
                        r"|do[-_ ]?n[o']?t[-_ ]?download", re.I)  # «DONT-DOWNLOAD-ME.zip» — автор просит не качать (CptnTrainer)


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.geturl(), r.read().decode("utf-8", "ignore")


def repos_of(m):
    txt = (m.get("authorSite") or "") + " " + m.get("descriptionRu", "") + " " + m.get("description", "")
    out = []
    if (m.get("gh") or {}).get("repo"):
        txt += " https://github.com/" + m["gh"]["repo"]
    for r in re.findall(r"https?://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)", txt):
        r = re.sub(r"\.git$", "", r)
        if r.split("/")[1] in ("releases", "issues", "blob", "tree") or r in out:
            continue
        out.append(r)
    author = re.sub(r"\W", "", (m.get("author") or "").lower())
    out.sort(key=lambda r: 0 if author and author in re.sub(r"\W", "", r.split("/")[0].lower()) else 1)
    return out


def score(name):
    n = name.lower()
    s = 0
    if re.search(r"win|x64|x86_64|windows", n): s += 5
    if n.endswith((".zip", ".7z", ".rar")): s += 3
    if n.endswith((".asi", ".exe", ".elf", ".dll", ".luau", ".msi")): s += 2
    if re.search(r"linux|macos|darwin|osx|arm64|appimage|flatpak|\.tar\.gz|\.deb$|\.rpm$", n): s -= 6
    if re.search(r"sdk|dev(eloper)?|debug|symbols|server", n): s -= 3
    if re.search(r"hotfix|patch[-_. ]?only|update[-_. ]?only|lite", n): s -= 2  # «hotfix» ставится поверх полной версии
    return s


def release(repo):
    final, _ = get("https://github.com/%s/releases/latest" % repo)
    m = re.search(r"/releases/tag/([^/?#]+)$", final)
    if not m:
        return None
    tag = m.group(1)
    _, h = get("https://github.com/%s/releases/expanded_assets/%s" % (repo, tag))
    assets = []
    for li in re.findall(r"<li[^>]*>(.*?)</li>", h, re.S):
        a = re.search(r'href="(/[^"]+/releases/download/[^"]+)"', li)
        if not a:
            continue
        url = "https://github.com" + a.group(1)
        name = urllib.request.unquote(url.rsplit("/", 1)[1])
        if SKIP_ASSET.search(name):
            continue
        size = re.search(r">\s*([\d.]+ [KMG]?B)\s*</span>", li)
        date = re.search(r'datetime="([^"]+)"', li)
        assets.append({"name": name, "url": url, "size": size.group(1) if size else "", "date": date.group(1)[:10] if date else ""})
    if not assets:
        return {"repo": repo, "tag": tag, "assets": [], "main": None}
    main = max(assets, key=lambda x: score(x["name"]))
    return {"repo": repo, "tag": tag, "date": main["date"], "assets": assets, "main": main["url"]}


def due(m, now):
    """Новые моды — сразу, уже проверенные — не чаще раза в сутки (метка ghChecked)."""
    t = m.get("ghChecked")
    if not t:
        return True
    try:
        return (now - datetime.datetime.fromisoformat(t)).total_seconds() >= 23 * 3600
    except ValueError:
        return True


def main():
    path = os.path.join(ROOT, "data", "catalog-full.json")
    mods = json.load(open(path, encoding="utf-8"))
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None, microsecond=0)
    todo = [m for m in mods if repos_of(m) and due(m, now)]
    for m in mods:
        if not repos_of(m):
            m.pop("gh", None)
    print("GitHub-релизы: проверяю %d модов (остальные проверены за последние сутки)" % len(todo))

    def work(m):
        rs = repos_of(m)
        old_gh = m.pop("gh", None)
        failed = 0
        for r in rs[:3]:
            try:
                rel = release(r)
            except Exception as e:
                rel = None
                if getattr(e, "code", 0) not in (404, 410, 451):  # репозиторий удалён или закрыт: старая ссылка мертва
                    failed += 1
            time.sleep(0.4)
            if rel and rel["main"]:
                m["gh"] = rel
                m["ghChecked"] = now.isoformat()
                print("  ⬇ %-45s %s" % (m["name"][:45], rel["main"].rsplit("/", 1)[1]), flush=True)
                return
            if rel and not m.get("gh"):
                m["gh"] = rel
        # релиза с файлами нет: архив исходников (скрипты Luau, плагины-исходники) — тоже прямое скачивание
        for r in rs[:3]:
            url = "https://github.com/%s/archive/HEAD.zip" % r
            try:
                req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    if resp.status == 200 and "text/html" not in resp.headers.get("Content-Type", ""):  # пустой репозиторий отдаёт страницу
                        name = r.split("/")[1] + "-source.zip"
                        m["gh"] = {"repo": r, "tag": "исходники", "assets": [{"name": name, "url": url, "size": "", "date": ""}],
                                   "main": url, "source": True}
                        m["ghChecked"] = now.isoformat()
                        print("  ⬇ %-45s %s (исходники)" % (m["name"][:45], name), flush=True)
                        return
            except Exception:
                pass
            time.sleep(0.3)
        if failed and old_gh:
            m["gh"] = old_gh  # GitHub не ответил — оставляем старую ссылку, проверим в следующий раз
            return
        m.pop("gh", None)
        m["ghChecked"] = now.isoformat()

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(work, todo))
    direct = sum(1 for m in mods if m.get("gh", {}).get("main"))
    repo = sum(1 for m in mods if m.get("gh") and not m["gh"].get("main"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(mods, f, ensure_ascii=False)
    print("Прямое скачивание: %d, только страница GitHub: %d, без GitHub: %d" % (direct, repo, len(mods) - direct - repo))


if __name__ == "__main__":
    main()
