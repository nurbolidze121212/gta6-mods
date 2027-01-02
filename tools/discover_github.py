"""Источник: сам GitHub — новые моды GTA 6, которых ещё нет ни на одном сайте-каталоге.

Запуск:  python tools/discover_github.py          (автосборка, каждый запуск)
         python tools/discover_github.py владелец/репозиторий  (добавить конкретный мод)
Ищет репозитории по запросам вроде «gta6 mod», «vicehook», «gta vi luau» и берёт только похожие на настоящий мод:
  - не форк, не архив, создан больше 2 дней назад, звёзд не меньше 5;
  - в названии/описании есть GTA 6 И слово про мод (plugin, asi, luau, trainer, menu, payload…);
  - есть релиз с файлом или звёзд не меньше 20 (тогда качается архив исходников);
  - без признаков мусора и подделок: «скачать GTA 6 бесплатно», crack, apk, generator, куча эмодзи и т. п.
Ещё берёт репозитории авторов из каталога gta6repo.com (tools/source_gta6repo.py): для них нужен релиз с файлом, звёзды не важны.
Новые моды пишутся в data/catalog-full.json с site="github"; прямую ссылку на файл находит github_releases.py.
Описание — README репозитория, фото — картинки из README (иначе превью репозитория, см. build_site.py).
"""
import datetime
import importlib.util
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FULL = os.path.join(ROOT, "data", "catalog-full.json")
STATE = os.path.join(ROOT, "data", "discover-state.json")
sys.stdout.reconfigure(encoding="utf-8")

spec = importlib.util.spec_from_file_location("uc", os.path.join(ROOT, "tools", "update_catalog.py"))
uc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(uc)

import github_releases as gr  # noqa: E402
import source_gta6repo  # noqa: E402

QUERIES = ["gta6 mod", "gta vi mod", "gta6 vicehook", "gta6 vise", "gta vi luau", "gta6 asi plugin", "gta6 trainer",
           "gta6 ps5 payload", "gta vi plugin", "leonida mod"]
GTA6 = re.compile(r"gta ?6|gta ?vi\b|gtavi|grand theft auto vi\b|leonida|vicehook|\bvise\b", re.I)
MODISH = re.compile(r"\bmod|plugin|\basi\b|luau|trainer|menu|script|payload|vicehook|\bvise\b|loader|editor|emote|\bhud\b|radio|camera|"
                    r"graphics|reshade|save|tool|patch|fix|unlock|controls|overhaul|phone", re.I)
SPAM = re.compile(r"free download|download (gta ?6|gta ?vi|full)|full game|crack|keygen|torrent|\bapk\b|android|\bios\b|leak|beta access|"
                  r"executor|robux|generator|unlock(ed)? (the )?full|pc download|official game|activation|license key|clip generator|"
                  r"news|actualit|blog|wallpaper|launcher for gta 6 download", re.I)
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
HDR = {"User-Agent": "vice-mods-catalog", "Accept": "application/vnd.github+json"}
if os.environ.get("GITHUB_TOKEN"):
    HDR["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]


def api(path, accept=None):
    h = dict(HDR)
    if accept:
        h["Accept"] = accept
    for n in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request("https://api.github.com" + path, headers=h), timeout=30) as r:
                return r.read().decode("utf-8", "ignore") if accept else json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                time.sleep(65)
                continue
            return None
        except Exception:
            time.sleep(5)
    return None


def pretty(name):
    s = re.sub(r"[-_]+", " ", name)
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s)
    return s.strip()


def readme_images(html, repo):
    out = []
    for src in re.findall(r'<img[^>]+src="([^"]+)"', html or ""):
        src = src.replace("&amp;", "&")
        if src.startswith("/"):
            src = "https://github.com" + src
        if not src.startswith("https://") or re.search(r"shields\.io|badge|\.svg(\?|$)|gravatar|avatars\.githubusercontent|stars?\.png|star-history", src):
            continue
        if src not in out:
            out.append(src)
    return out[:4]


def main():
    today = datetime.date.today().isoformat()
    state = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {}
    mods = json.load(open(FULL, encoding="utf-8"))
    have_repo, have_name = set(), set()
    for m in mods:
        # «уже есть» — только если репозиторий и есть источник этого мода (ссылки в чужих описаниях не в счёт)
        for u in [m.get("authorSite") or ""]:
            r = re.search(r"github\.com/([\w.-]+/[\w.-]+)", u)
            if r:
                have_repo.add(r.group(1).lower().removesuffix(".git"))
        if (m.get("gh") or {}).get("repo"):
            have_repo.add(m["gh"]["repo"].lower())
        have_name.add(uc.norm(m["name"]))
    seen, found = set(), []
    now = datetime.datetime.now(datetime.timezone.utc)
    # --repo владелец/имя — добавить конкретный репозиторий (те же проверки, кроме поиска)
    manual = [a for a in sys.argv[1:] if re.fullmatch(r"[\w.-]+/[\w.-]+", a)]
    for repo in manual:
        it = api("/repos/" + repo)
        if it and it["full_name"].lower() not in have_repo:
            found.append(it)
    for q in ([] if manual else QUERIES):
        j = api("/search/repositories?per_page=50&sort=updated&q=" + urllib.parse.quote(q + " fork:false archived:false"))
        time.sleep(2.2 if os.environ.get("GITHUB_TOKEN") else 7)
        for it in (j or {}).get("items", []):
            full = it["full_name"].lower()
            if full in seen or full in have_repo:
                continue
            seen.add(full)
            text = " ".join([it["name"], it.get("description") or "", " ".join(it.get("topics") or [])])
            age = (now - datetime.datetime.fromisoformat(it["created_at"].replace("Z", "+00:00"))).days
            if it.get("fork") or it.get("archived") or it["stargazers_count"] < 5 or age < 2:
                continue
            if not (GTA6.search(text) and MODISH.search(text)) or SPAM.search(text) or len(EMOJI.findall(text)) > 3:
                continue
            if uc.norm(pretty(it["name"])) in have_name:
                continue
            found.append(it)
    # репозитории авторов из gta6repo.com; без готового файла — пробуем снова через неделю (tried)
    tried = {r: d for r, d in state.get("tried", {}).items() if (datetime.date.today() - datetime.date.fromisoformat(d)).days < 7}
    visible = {uc.norm(m["name"]) for m in mods if (m.get("gh") or {}).get("main")}
    linked = 0
    for g6 in ([] if manual else source_gta6repo.new_mods()):
        repo, name = g6["repo"], uc.norm(g6["name"])
        if repo.lower() in have_repo | seen or repo in tried or name in visible:
            continue
        seen.add(repo.lower())
        # мод уже в каталоге без файла и автор тот же — даём ему репозиторий, новую страницу не заводим
        same = next((m for m in mods if uc.norm(m["name"]) == name and gr.same_author(m, repo)), None)
        if same:
            same["authorSite"] = "https://github.com/" + repo
            linked += 1
            continue
        it = api("/repos/" + repo)
        if not it:
            continue  # не ответил или удалён — в следующий запуск
        tried[repo] = today
        if not it.get("archived") and it["full_name"].lower() not in have_repo and not SPAM.search(it["name"] + " " + (it.get("description") or "")):
            found.append(it)
    state["tried"] = tried
    print("GitHub-поиск модов: кандидатов %d, репозиторий найден для скрытых: %d" % (len(found), linked))
    added = 0
    for it in found:
        repo = it["full_name"]
        if uc.ADULT.search(" ".join([it["name"], it.get("description") or "", " ".join(it.get("topics") or [])])):
            print("  - 18+ (откровенное), пропускаю:", repo)
            continue
        rel = api("/repos/%s/releases/latest" % repo)
        assets = [a for a in (rel or {}).get("assets", []) if not re.search(r"sha256|\.sig$|\.txt$|\.json$", a["name"], re.I)]
        if not assets and it["stargazers_count"] < 20:
            continue
        html = api("/repos/%s/readme" % repo, accept="application/vnd.github.html") or ""
        desc = uc.clean_html(html)[:20000] if html else ""
        mid = ("gh-" + re.sub(r"[^a-z0-9]+", "-", repo.lower())).strip("-")[:48]
        folder = os.path.join(ROOT, "img", "mods", mid)
        images = []
        for i, src in enumerate(readme_images(html, repo), 1):
            try:
                data = urllib.request.urlopen(urllib.request.Request(src, headers={"User-Agent": "vice-mods-catalog"}), timeout=30).read()
                if len(data) < 5000 or len(data) > 15e6 or not re.match(rb"\x89PNG|\xff\xd8\xff|GIF8|RIFF....WEBP", data[:12], re.S):
                    continue
                ext = ".png" if data[:4] == b"\x89PNG" else ".gif" if data[:3] == b"GIF" else ".webp" if data[:4] == b"RIFF" else ".jpg"
                os.makedirs(folder, exist_ok=True)
                path = os.path.join(folder, "%d%s" % (len(images) + 1, ext))
                open(path, "wb").write(data)
                if ext == ".gif":  # анимацию превращаем в первый кадр WebP
                    from PIL import Image
                    with Image.open(path) as im:
                        im.convert("RGB").save(path[:-4] + ".webp", "WEBP", quality=82)
                    os.remove(path)
                    path = path[:-4] + ".webp"
                images.append(os.path.relpath(path, ROOT).replace("\\", "/"))
            except Exception:
                pass
        title = pretty(it["name"])
        short = (it.get("description") or "").strip()
        if uc.norm(short).startswith(uc.norm(title)):  # «GTA6 Tifa — GTA6 Tifa | …» -> берём описание как название
            title, short = re.split(r"\s[|—–]\s", short, maxsplit=1)[0].strip(), (re.split(r"\s[|—–]\s", short, maxsplit=1) + [""])[1].strip()
        date = ((rel or {}).get("published_at") or it["pushed_at"])[:10]
        mods.append({
            "id": mid, "site": "github", "url": it["html_url"], "name": title + (" — " + re.split(r"(?<=[.!?])\s", short)[0][:90].rstrip(".") if short else ""),
            "author": it["owner"]["login"], "authorSite": it["html_url"],
            "cat": "GTA 6 / GitHub", "category": uc.category("", title + " " + short),
            "date": date, "downloads": sum(a.get("download_count", 0) for a in assets), "likes": it["stargazers_count"],
            "votes": 0, "rating": 0.0, "comments": 0, "size": "",
            "short": short[:220], "description": desc, "files": [], "images": images,
        })
        have_repo.add(repo.lower())
        added += 1
        print("  + %-40s ★%-4d %s" % (repo[:40], it["stargazers_count"], "релиз " + rel["tag_name"] if assets else "исходники"))
    if added or linked:
        mods.sort(key=lambda m: m.get("date", ""), reverse=True)
        json.dump(mods, open(FULL, "w", encoding="utf-8"), ensure_ascii=False)
    state["last"] = today
    json.dump(state, open(STATE, "w", encoding="utf-8"))
    print("GitHub-поиск модов: добавлено %d" % added)


if __name__ == "__main__":
    main()
