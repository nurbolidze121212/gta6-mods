"""Ищет на GitHub моды, у которых файл есть только на libertycity / vgtimes.

Запуск: python tools/find_on_github.py
Кандидаты: репозитории автора (api.github.com/users/<ник>/repos) и поиск GitHub по названию.
Совпадение: ник похож на автора + половина слов названия, либо (ник другой) полное название из 2+ слов,
упоминание GTA 6 в описании репозитория и слово из пояснения к моду. --force — искать заново все скрытые. Найденный репозиторий пишется в authorSite — дальше его подхватит github_releases.py.
Поиск GitHub без входа: 10 запросов в минуту, поэтому идёт медленно (около 7 с на мод).
"""
import difflib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FULL = os.path.join(ROOT, "data", "catalog-full.json")
sys.stdout.reconfigure(encoding="utf-8")


GTA_CTX = re.compile(r"\bgta|grand ?theft|vice ?city|leonida|\blucia\b|\bjason\b|\bvise\b|vicehook|\bluau\b|\blarp|\bvictory\b|\bdarner\b|\bvodka\b|ifruit|\brage\b", re.I)
STOP = {"gta", "gta6", "gtavi", "mod", "mods", "the", "and", "for", "with", "vodka", "larp", "xbox", "ps5", "victory", "vise", "darner", "menu"}
HDR = {"User-Agent": "vice-mods-catalog", "Accept": "application/vnd.github+json"}
if os.environ.get("GITHUB_TOKEN"):
    HDR["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]  # в GitHub Actions: 30 поисков в минуту, 1000 запросов в час
core_left = [60]  # остаток лимита api.github.com (без токена 60 в час)


def squash(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def split_name(name):
    """«Название — пояснение» -> («Название», «пояснение»). На источниках тире иногда приходит как «�»."""
    parts = re.split(r"\s[—–\-\ufffd]\s|\(|\[|:|\|", name, maxsplit=1)
    return parts[0], (parts[1] if len(parts) > 1 else "")


def words(name):
    base = split_name(name)[0]
    return [w for w in re.findall(r"[A-Za-z0-9]{3,}", base) if w.lower() not in STOP]


def api(url):
    req = urllib.request.Request(url, headers=HDR)
    for n in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                if "/search/" not in url:
                    core_left[0] = int(r.headers.get("X-RateLimit-Remaining", core_left[0]))
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (403, 429) and "/search/" in url:
                time.sleep(65)
                continue
            if e.code in (403, 429):
                core_left[0] = 0
            return None
        except Exception:
            time.sleep(5)
    return None


def search(q):
    j = api("https://api.github.com/search/repositories?per_page=10&q=" + urllib.parse.quote(q))
    return (j or {}).get("items", [])


_user_repos = {}


def user_repos(login):
    """Репозитории автора по его нику (если ник на источнике совпадает с GitHub). Кэш на запуск."""
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?", login or ""):
        return []
    if login.lower() not in _user_repos:
        j = api("https://api.github.com/users/%s/repos?per_page=100&sort=updated" % login) if core_left[0] > 5 else None
        _user_repos[login.lower()] = j if isinstance(j, list) else []
    return _user_repos[login.lower()]


def owner_like(author, owner):
    a, o = squash(author), squash(owner)
    if len(a) < 3 or len(o) < 3:
        return False
    return a in o or o in a or difflib.SequenceMatcher(None, a, o).ratio() >= 0.8


def repo_words(name):
    """«Drive_Autonomous» -> ["drive", "autonomous"], «ViceDealerships» -> ["vice", "dealerships"]."""
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name or "")
    return [w.lower() for w in re.findall(r"[A-Za-z0-9]+", name)]


def name_score(tokens, repo_name):
    """Доля значимых слов названия мода, которые есть в имени репозитория целыми словами
    (или склейкой соседних слов: «ViceDealerships» = «vice-dealerships»)."""
    rw = repo_words(repo_name)
    joins = {"".join(rw[i:j]) for i in range(len(rw)) for j in range(i + 1, min(len(rw), i + 4) + 1)}
    return sum(1 for t in tokens if squash(t) in joins) / len(tokens) if tokens else 0


def match(m, items):
    """Лучший репозиторий из кандидатов или None.
    Ник автора совпадает — хватает половины слов названия.
    Ник другой (часто на libertycity выкладывает не тот же ник) — нужно полное совпадение названия
    из 2+ слов, упоминание GTA 6 в описании репозитория и хотя бы одно слово из пояснения к моду."""
    authors = [a.strip() for a in re.split(r"[,&]", m.get("author") or "") if a.strip()]
    tokens = words(m["name"])
    base = squash(" ".join(tokens))
    extra = {w.lower() for w in re.findall(r"[A-Za-z]{4,}", split_name(m["name"])[1]) if w.lower() not in STOP}
    best, best_s = None, 0
    for it in items:
        if it.get("fork"):
            continue  # форк — не автор
        owner, repo = it["owner"]["login"], it["name"]
        text = " ".join([repo, it.get("description") or "", " ".join(it.get("topics") or [])])
        ns = name_score(tokens, repo)
        if base and len(base) >= 5 and squash(repo) == base:
            ns = 1.0
        own = any(owner_like(a, owner) for a in authors)
        if own and ns >= 0.5:
            s = 2 + ns
        elif (not own and ns >= 1.0 and len(tokens) >= 2 and len(base) >= 8 and GTA_CTX.search(text)
              and (not extra or extra & {w.lower() for w in re.findall(r"[A-Za-z]{4,}", text)})):
            s = 1 + ns
        else:
            continue
        if s > best_s:
            best, best_s = it["full_name"], s
    return best


def main():
    force = "--force" in sys.argv[1:]
    mods = json.load(open(FULL, encoding="utf-8"))
    # каждый мод ищем не чаще раза в 7 дней (метка ghSearched); --force — искать все заново
    import datetime
    today = datetime.date.today()
    def due(m):
        d = m.get("ghSearched")
        return force or not d or (today - datetime.date.fromisoformat(d)).days >= 7
    todo = [m for m in mods if not (m.get("gh") or {}).get("main") and m.get("category") != "saves"
            and m.get("site") in ("libertycity", "vgtimes") and due(m)]
    print("Ищу на GitHub: %d модов (сохранения пропускаю — их не выкладывают на GitHub)" % len(todo))
    found = 0
    pause = 2.2 if os.environ.get("GITHUB_TOKEN") else 6.5
    for i, m in enumerate(todo, 1):
        w = words(m["name"])
        if not w:
            continue
        cands = []
        for a in re.split(r"[,&]", m.get("author") or ""):
            cands += user_repos(a.strip())
        repo = match(m, cands)
        if not repo:
            cands = search(" ".join(w[:4]) + " in:name,description")
            time.sleep(pause)
            repo = match(m, cands)
        if not repo and len(w) > 1:
            cands = search(" ".join(w[:3]) + " gta")
            time.sleep(pause)
            repo = match(m, cands)
        m["ghSearched"] = today.isoformat()
        if repo:
            m["authorSite"] = "https://github.com/" + repo
            found += 1
            print("  ✓ %3d/%d %-50s -> %s" % (i, len(todo), m["name"][:50], repo), flush=True)
    json.dump(mods, open(FULL, "w", encoding="utf-8"), ensure_ascii=False)
    print("Найдено на GitHub: %d из %d" % (found, len(todo)))


if __name__ == "__main__":
    main()
