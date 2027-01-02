"""Находит прямые ссылки на файлы GitHub-релизов для модов из каталога.

Запуск:  python tools/github_releases.py   (вызывается и из update_catalog.py)
Пишет в data/catalog-full.json поле "gh": {repo, tag, date, assets:[{name,url,size}], main}
Кнопка «Скачать» на сайте качает gh.main сразу, без перехода на другие сайты.
"""
import datetime
import io
import json
import os
import re
import sys
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
sys.stdout.reconfigure(encoding="utf-8")
SKIP_ASSET = re.compile(r"sha256|sha1|md5|checksum|\.sig$|\.asc$|\.txt$|\.json$|\.pdb$|\.jpe?g$|\.png$|\.\d\d\d$|symbols|source code"
                        r"|do[-_ ]?n[o']?t[-_ ]?download", re.I)  # «DONT-DOWNLOAD-ME.zip» — автор просит не качать (CptnTrainer)


def get(url, method="GET"):
    req = urllib.request.Request(url, method=method, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.geturl(), r.read().decode("utf-8", "ignore")


# общие слова и имена загрузчиков: по ним нельзя решить, что репозиторий относится к этому моду
GENERIC = set("gta gta6 gtavi gta5 gtav mod mods menu trainer the and for with from your game auto theft grand leonida vice story mode loader "
              "script scripts plugin new version custom real save editor tool radio cars car player play character pack ps5 xbox windows fix all "
              "more any you into over that this download source github vise vicehook kerosene viper victory larp vodka".split())
NOT_OWN = {"lc249921": "gr33k/Leonida-MP3-Builder"}  # тот же автор, но другой мод


def flat(s):
    return re.sub(r"[\W_]", "", s.lower())


def same_author(m, repo):
    owner = flat(repo.split("/", 1)[0])
    authors = [flat(a) for a in [m.get("author") or ""] + re.split(r"[,&/]", m.get("author") or "")]
    return any(len(a) > 2 and (a in owner or owner in a) for a in authors)


def is_own(m, repo):
    """Репозиторий самого мода, а не загрузчика, на который ссылается описание (иначе «Скачать» отдаёт чужой файл)."""
    if NOT_OWN.get(m["id"].split("-")[0]) == repo:
        return False
    if ("github.com/" + repo).lower() in (m.get("authorSite") or "").lower():
        return True
    if same_author(m, repo):
        return True
    name = repo.split("/", 1)[1]
    title = flat((m.get("name") or "") + (m.get("ru") or "") + m["id"].split("-", 1)[-1])
    if len(flat(name)) > 4 and flat(name) in title:
        return True
    words = re.findall(r"[a-z0-9]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", name).lower())
    return any(len(w) > 2 and w not in GENERIC and not w.isdigit() and w in title for w in words)


def repos_of(m):
    txt = (m.get("authorSite") or "") + " " + m.get("descriptionRu", "") + " " + m.get("description", "")
    out = []
    if (m.get("gh") or {}).get("repo"):
        txt += " https://github.com/" + m["gh"]["repo"]
    for r in re.findall(r"https?://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)", txt):
        r = re.sub(r"\.git$", "", r)
        if r.split("/")[1] in ("releases", "issues", "blob", "tree") or r in out or not is_own(m, r):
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
    if re.search(r"(?<![a-z])(source|src)(?![a-z])", n): s -= 8  # архив исходников рядом с готовой сборкой
    if re.search(r"hotfix|patch[-_. ]?only|update[-_. ]?only|lite", n): s -= 2  # «hotfix» ставится поверх полной версии
    return s


def release(repo):
    if os.environ.get("GITHUB_TOKEN"):  # автосборка: страницы github.com там часто не отвечают, API с токеном надёжнее
        req = urllib.request.Request("https://api.github.com/repos/%s/releases/latest" % repo, headers={
            "User-Agent": UA, "Accept": "application/vnd.github+json", "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"]})
        with urllib.request.urlopen(req, timeout=30) as r:  # 404 — нет репозитория или релизов
            d = json.load(r)
        return pick(repo, d["tag_name"], [
            {"name": a["name"], "url": a["browser_download_url"], "date": a["updated_at"][:10],
             "size": "%.1f MB" % (a["size"] / 1048576) if a["size"] >= 1048576 else "%.0f KB" % max(1, a["size"] / 1024)}
            for a in d["assets"] if not SKIP_ASSET.search(a["name"])])
    final, _ = get("https://github.com/%s/releases/latest" % repo, "HEAD")  # нужен только адрес, сама страница грузится до 20 с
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
    return pick(repo, tag, assets)


def pick(repo, tag, assets):
    if not assets:
        return {"repo": repo, "tag": tag, "assets": [], "main": None}
    main = max(assets, key=lambda x: (score(x["name"]), -len(x["name"])))  # при равенстве — короткое имя: длинные обычно варианты
    return {"repo": repo, "tag": tag, "date": main["date"], "assets": assets, "main": main["url"]}


def hollow(head, limit):
    """Архив целиком уместился в limit байт и в нём нет ничего, кроме README и служебных файлов."""
    if len(head) >= limit:
        return False
    names = [n.split("/", 1)[-1] for n in zipfile.ZipFile(io.BytesIO(head)).namelist() if not n.endswith("/")]
    return not any(not re.match(r"(readme|license|changelog|\.git)", n, re.I) for n in names)


def due(m, now):
    """Новые моды — сразу, уже проверенные — не чаще раза в сутки (метка ghChecked)."""
    gh = m.get("gh") or {}
    if gh.get("source") or (gh and not gh.get("page") and gh["repo"] not in repos_of(m)):
        return True  # исходники — запасной вариант, каждый запуск ищем готовый релиз; чужой репозиторий меняем сразу
    t = m.get("ghChecked")
    if not t:
        return True
    try:
        return (now - datetime.datetime.fromisoformat(t)).total_seconds() >= 23 * 3600
    except ValueError:
        return True


GONE = (404, 410, 451)  # репозиторий удалён или закрыт: старая ссылка мертва


def refresh(m, now):
    """Обновляет m["gh"]: файл релиза, иначе архив исходников. Если GitHub не ответил — старая ссылка остаётся."""
    rs = repos_of(m)
    old_gh = m.pop("gh", None)
    failed = 0
    for r in rs[:3]:
        try:
            rel = release(r)
        except Exception as e:
            rel = None
            failed += getattr(e, "code", 0) not in GONE
        time.sleep(0.4)
        if rel and rel["main"]:
            m["gh"] = rel
            m["ghChecked"] = now.isoformat()
            print("  ⬇ %-45s %s" % (m["name"][:45], rel["main"].rsplit("/", 1)[1]), flush=True)
            return
        if rel and not m.get("gh"):
            m["gh"] = rel
    # релиза с файлами нет (и GitHub это подтвердил): архив исходников (скрипты Luau, плагины-исходники) — тоже прямое скачивание
    for r in [] if failed else rs[:3]:
        url = "https://github.com/%s/archive/HEAD.zip" % r
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as resp:
                head = resp.read(65536)
                if head.startswith(b"PK") and not hollow(head, 65536):  # пустой репозиторий отдаёт страницу или один README
                    name = r.split("/")[1] + "-source.zip"
                    m["gh"] = {"repo": r, "tag": "исходники", "assets": [{"name": name, "url": url, "size": "", "date": ""}],
                               "main": url, "source": True}
                    m["ghChecked"] = now.isoformat()
                    print("  ⬇ %-45s %s (исходники)" % (m["name"][:45], name), flush=True)
                    return
        except Exception as e:
            failed += getattr(e, "code", 0) not in GONE
        time.sleep(0.3)
    m.pop("gh", None)
    if failed:
        if old_gh and old_gh["repo"] in rs:
            m["gh"] = old_gh
        return
    m["ghChecked"] = now.isoformat()


def main():
    path = os.path.join(ROOT, "data", "catalog-full.json")
    mods = json.load(open(path, encoding="utf-8"))
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None, microsecond=0)
    ours = [m for m in mods if not (m.get("gh") or {}).get("page")]  # page — файл не с GitHub, его ведёт find_on_gtahub.py
    todo = [m for m in ours if repos_of(m) and due(m, now)]
    for m in ours:
        if not repos_of(m):
            m.pop("gh", None)
    print("GitHub-релизы: проверяю %d модов (остальные проверены за последние сутки)" % len(todo))

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(lambda m: refresh(m, now), todo))
    direct = sum(1 for m in mods if m.get("gh", {}).get("main"))
    repo = sum(1 for m in mods if m.get("gh") and not m["gh"].get("main"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(mods, f, ensure_ascii=False)
    print("Прямое скачивание: %d, только страница GitHub: %d, без GitHub: %d" % (direct, repo, len(mods) - direct - repo))


if __name__ == "__main__":
    main()
