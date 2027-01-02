"""Источник: gta6repo.com — каталог модов GTA 6. Берём оттуда только адрес репозитория автора:
описание, фото и сам файл — с GitHub автора. Отдельно не запускается, вызывает tools/discover_github.py.
Страница каждого мода открывается один раз, результат — в data/gta6repo-state.json (адрес -> репозиторий или "").
"""
import collections
import html
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor

import github_releases as gr

STATE = os.path.join(gr.ROOT, "data", "gta6repo-state.json")
SITEMAP = "https://gta6repo.com/sitemap-mods.xml"


def parse(url, page):
    """Мод со страницы: {name, author, repo}. repo пустой, если своего репозитория у мода не видно."""
    app = {}
    for blob in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        try:
            data = json.loads(blob)
        except ValueError:
            continue
        for it in data.get("@graph", [data]) if isinstance(data, dict) else []:
            if it.get("@type") == "SoftwareApplication":
                app = it
    author = app.get("author")
    m = {"id": "g6-" + url.rsplit("/", 1)[-1], "name": html.unescape(app.get("name") or ""),
         "author": (author.get("name") or "") if isinstance(author, dict) else ""}
    # на странице есть и ссылки на загрузчики — берём самый частый репозиторий, который относится к самому моду
    repos = collections.Counter(re.sub(r"(\.git|\.)$", "", r) for r in re.findall(r"github\.com/([\w.-]+/[\w.-]+)", page))
    m["repo"] = next((r for r, _ in repos.most_common() if m["name"] and gr.is_own(m, r)), "")
    return m


def new_mods():
    """Все известные моды каталога; страницы открываем только новые."""
    state = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {}
    try:
        urls = {u for u in re.findall(r"<loc>([^<]+)", gr.get(SITEMAP)[1]) if "/mods/" in u and "?" not in u}
    except Exception as e:
        print("gta6repo: не ответил:", e)
        urls = set()

    def work(url):
        try:
            state[url] = parse(url, gr.get(url)[1])
        except Exception as e:
            print("  ✗", url, e)  # откроем в следующий раз

    todo = sorted(urls - set(state))
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(work, todo))
    json.dump(state, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("gta6repo: модов %d, новых страниц %d" % (len(state), len(todo)))
    return [m for m in state.values() if m["repo"]]
