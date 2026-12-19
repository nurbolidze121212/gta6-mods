"""Лента «Новости»: что нового в мире модов GTA 6 на нашем сайте.

Запуск:  python tools/news.py   (автосборка — после sync_r2_index.py, перед build_site.py)
Сравнивает каталог с прошлым запуском (data/news-state.json) и дописывает события в data/news.json:
  new    — мод появился на сайте (есть прямой файл);
  update — вышла новая версия (новый релиз на GitHub);
  hot    — раз в сутки: моды, которые быстрее всех набирают скачивания.
В ленту попадают только моды, которые есть на сайте, — у каждой новости кнопка «Скачать».
"""
import datetime
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FULL = os.path.join(ROOT, "data", "catalog-full.json")
STATE = os.path.join(ROOT, "data", "news-state.json")
NEWS = os.path.join(ROOT, "data", "news.json")
KEEP = 300
sys.stdout.reconfigure(encoding="utf-8")


def visible_ids(mods):
    raw = open(os.path.join(ROOT, "js", "local-files.js"), encoding="utf-8").read() if os.path.exists(os.path.join(ROOT, "js", "local-files.js")) else "{}"
    local = json.loads(raw[raw.index("{"):raw.rindex("}") + 1]) if "{" in raw else {}
    return {m["id"] for m in mods if local.get(m["id"]) or (m.get("gh") or {}).get("main")}


def tag(m):
    gh = m.get("gh") or {}
    return "" if gh.get("source") else gh.get("tag", "")


def main():
    mods = json.load(open(FULL, encoding="utf-8"))
    by = {m["id"]: m for m in mods}
    vis = visible_ids(mods)
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    today = now.date().isoformat()
    news = json.load(open(NEWS, encoding="utf-8")) if os.path.exists(NEWS) else []
    state = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {}
    seen = state.get("mods", {})
    events = []

    def add(kind, mid, when, text="", extra=None):
        ev = {"id": "%s-%s-%s" % (kind, mid, when[:10]), "type": kind, "mod": mid, "date": when, "text": text}
        if extra:
            ev.update(extra)
        events.append(ev)

    if not seen:
        # первый запуск: новыми считаем моды за последние 10 дней (по дате мода)
        since = (now.date() - datetime.timedelta(days=10)).isoformat()
        for mid in vis:
            d = by[mid].get("date", "")
            if d >= since:
                add("new", mid, d + "T12:00:00+00:00")
    else:
        for mid in vis:
            m, old = by[mid], seen.get(mid)
            if not old or not old.get("v"):
                add("new", mid, now.isoformat())
            elif tag(m) and old.get("tag") and tag(m) != old["tag"]:
                add("update", mid, now.isoformat(), "Вышла версия " + tag(m), {"tag": tag(m)})
    # хиты: раз в сутки — у кого больше всего новых скачиваний с прошлого дня
    if state.get("hotDay") != today:
        prev = state.get("dlDay", {})
        gain = sorted(((by[mid].get("downloads", 0) - prev.get(mid, by[mid].get("downloads", 0)), mid) for mid in vis), reverse=True)
        if not prev:  # нет вчерашних цифр — берём скорость: скачивания в день с момента выхода
            def speed(mid):
                d = by[mid].get("date") or today
                days = max(1, (now.date() - datetime.date.fromisoformat(d[:10])).days)
                return by[mid].get("downloads", 0) / days
            gain = sorted(((round(speed(mid)), mid) for mid in vis if (now.date() - datetime.date.fromisoformat((by[mid].get("date") or today)[:10])).days <= 14), reverse=True)
        for g, mid in gain[:3]:
            if g >= 30:
                add("hot", mid, now.isoformat(), ("+%d скачиваний за сутки" % g) if prev else ("%d скачиваний в день" % g),
                    {"gain": g, "perDay": 0 if prev else 1})
        state["hotDay"] = today
        state["dlDay"] = {mid: by[mid].get("downloads", 0) for mid in vis}
    have = {e["id"] for e in news}
    fresh = [e for e in events if e["id"] not in have]
    news = sorted(fresh + news, key=lambda e: e["date"], reverse=True)[:KEEP]
    state["mods"] = {mid: {"v": mid in vis, "tag": tag(by[mid])} for mid in by}
    json.dump(news, open(NEWS, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(state, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("Новости: +%d (всего %d)" % (len(fresh), len(news)))


if __name__ == "__main__":
    main()
