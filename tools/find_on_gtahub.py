"""Готовые файлы для модов, которых нет на GitHub: git.gtahub.st — туда авторы переезжают после удалений с GitHub.

Запуск:  python tools/find_on_gtahub.py   (автосборка — после github_releases.py)
Только для модов, которые уже есть в каталоге: на GTAHub много сборок самой игры, их не берём.
API и поиск сайт для роботов закрыл (robots.txt), поэтому читаем «Explore» (последние репозитории, копятся
в data/gtahub-repos.json) и страницу последнего релиза.
"""
import datetime
import html
import json
import os
import re
from urllib.parse import unquote

import github_releases as gr

BASE = "https://git.gtahub.st"
REPOS = os.path.join(gr.ROOT, "data", "gtahub-repos.json")
FULL = os.path.join(gr.ROOT, "data", "catalog-full.json")


def words(s):
    return re.findall(r"[a-z0-9]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", s).lower())


def matches(m, repo):
    """Название репозитория целыми словами есть в названии мода, и автор тот же."""
    owner, name = repo.split("/", 1)
    w = words(name)
    if len("".join(w)) < 6 or not set(w) - gr.GENERIC:
        return False
    if " %s " % " ".join(w) not in " %s %s " % (" ".join(words(m["name"])), m["id"].replace("-", " ")):
        return False
    a, o = "".join(words(m.get("author") or "")), "".join(words(owner))
    return len(a) > 1 and (o.startswith(a) or a.startswith(o))


def release(repo):
    final, page = gr.get("%s/%s/releases/latest" % (BASE, repo))
    tag = re.search(r"/releases/tag/([^/?#]+)$", final)
    if not tag:
        return None
    links = dict.fromkeys(re.findall(r'href="(?:%s)?(/%s/releases/download/[^"]+)"' % (re.escape(BASE), re.escape(repo)), page, re.I))
    assets = [{"name": unquote(html.unescape(u).rsplit("/", 1)[1]), "url": BASE + html.unescape(u), "size": "", "date": ""} for u in links]
    rel = gr.pick(repo, unquote(tag.group(1)), [a for a in assets if not gr.SKIP_ASSET.search(a["name"])])
    return dict(rel, page="%s/%s" % (BASE, repo)) if rel["main"] else None


def main():
    mods = json.load(open(FULL, encoding="utf-8"))
    repos = json.load(open(REPOS, encoding="utf-8")) if os.path.exists(REPOS) else []
    try:
        page = gr.get(BASE + "/explore/repos")[1]
        repos = sorted(set(repos) | set(re.findall(r'<a class="[^"]*name[^"]*" href="/([\w.-]+/[\w.-]+)"', page)))
        json.dump(repos, open(REPOS, "w", encoding="utf-8"), indent=0)
    except Exception as e:
        print("GTAHub не ответил:", e)
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None, microsecond=0)
    found = 0
    for m in mods:
        gh = m.get("gh") or {}
        if gh.get("main") and not (gh.get("page") and gr.due(m, now)):
            continue
        for repo in [gh["repo"]] if gh.get("page") else [r for r in repos if not r.startswith("github/") and matches(m, r)]:
            try:
                rel = release(repo)
            except Exception as e:
                print("  ✗", repo, e)  # старая ссылка остаётся до следующего запуска
                if getattr(e, "code", 0) in gr.GONE:
                    m.pop("gh", None)
                continue
            if rel:
                m["gh"], m["ghChecked"] = rel, now.isoformat()
                found += 1
                print("  ⬇ %-45s %s" % (m["name"][:45], rel["main"]))
                break
    json.dump(mods, open(FULL, "w", encoding="utf-8"), ensure_ascii=False)
    print("GTAHub: известно репозиториев %d, файлов найдено или обновлено %d" % (len(repos), found))


if __name__ == "__main__":
    main()
