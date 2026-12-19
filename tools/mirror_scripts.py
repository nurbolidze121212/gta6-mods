"""Зеркалирует безопасные скрипты с GitHub (.luau и, по флагу, исходники) в files/<id>/,
чтобы они скачивались прямо с нашего сайта (Cloudflare Pages), а не с GitHub.

Запуск:
  python tools/mirror_scripts.py                 # только текстовые .luau-скрипты
  python tools/mirror_scripts.py --sources       # + архивы исходников GitHub (до 24 МБ)

Безопасность:
  - скачиваются только прямые .luau-файлы (проверяется, что это UTF-8 текст)
    и, при --sources, архивы исходного кода archive/HEAD.zip с GitHub;
  - исполняемые файлы (.exe, .dll, .asi, .elf, .msi) и сайты libertycity/vgtimes
    никогда не скачиваются;
  - файлы больше 24 МБ пропускаются (лимит Cloudflare Pages — 25 МБ).
"""
import json
import os
import sys
import time
import urllib.request
from urllib.parse import unquote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FULL = os.path.join(ROOT, "data", "catalog-full.json")
FILES_DIR = os.path.join(ROOT, "files")
UA = "vice-mods-mirror/1.0"
MAX_BYTES = 24 * 1024 * 1024
sys.stdout.reconfigure(encoding="utf-8")


def safe_name(name):
    name = unquote(name).replace("\\", "/").rsplit("/", 1)[-1].strip()
    return "".join(c for c in name if c.isalnum() or c in "._- ") or "script.luau"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=45) as r:
        cl = r.headers.get("Content-Length")
        if cl and int(cl) > MAX_BYTES:
            return None, "больше 24 МБ"
        data = r.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            return None, "больше 24 МБ"
        return data, None


def is_text_luau(data):
    if not data or b"\x00" in data:
        return False
    head = data[:200].lstrip().lower()
    if head.startswith((b"<!doctype", b"<html")):
        return False
    try:
        data.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


LICENSES = os.path.join(ROOT, "data", "licenses.json")


def license_of(repo, cache):
    """Лицензия репозитория (кэш на 30 дней). Копию исходников на своём сайте держим только при открытой лицензии."""
    c = cache.get(repo)
    if c and time.time() - c[1] < 30 * 86400:
        return c[0]
    hdr = {"User-Agent": UA, "Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        hdr["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    try:
        with urllib.request.urlopen(urllib.request.Request("https://api.github.com/repos/" + repo, headers=hdr), timeout=30) as r:
            spdx = ((json.load(r).get("license") or {}).get("spdx_id") or "")
    except Exception:
        return c[0] if c else None  # не ответил — решим в следующий раз
    cache[repo] = [spdx, time.time()]
    return spdx


def main():
    include_sources = "--sources" in sys.argv[1:]
    lic_cache = json.load(open(LICENSES, encoding="utf-8")) if os.path.exists(LICENSES) else {}
    mods = json.load(open(FULL, encoding="utf-8"))
    os.makedirs(FILES_DIR, exist_ok=True)

    targets = []
    for m in mods:
        gh = m.get("gh") or {}
        url = gh.get("main") or ""
        if not url.startswith("https://github.com/"):
            continue
        is_luau = url.lower().endswith(".luau")
        is_src = bool(gh.get("source")) and "/archive/" in url
        if not is_luau and include_sources and is_src:
            spdx = license_of(gh.get("repo", ""), lic_cache)
            if not spdx or spdx == "NOASSERTION":
                continue  # без открытой лицензии — только прямая ссылка на GitHub, копию у себя не держим
        if is_luau or (include_sources and is_src):
            assets = gh.get("assets") or []
            a = next((x for x in assets if x.get("url") == url), {})
            name = safe_name(a.get("name") or url.rsplit("/", 1)[-1])
            targets.append((m["id"], m.get("name", m["id"]), url, name, is_luau))

    print("Скриптов к зеркалированию: %d (источники: %s)" % (len(targets), ".luau + исходники" if include_sources else "только .luau"))
    ok = skip = err = 0
    for mid, title, url, name, is_luau in targets:
        dest_dir = os.path.join(FILES_DIR, mid)
        dest = os.path.join(dest_dir, name)
        # .luau с тегом релиза не меняется; архив исходников (HEAD) обновляем раз в сутки
        fresh = is_luau or time.time() - os.path.getmtime(dest) < 23 * 3600 if os.path.isfile(dest) else False
        if os.path.isfile(dest) and os.path.getsize(dest) > 0 and fresh:
            skip += 1
            print("  = уже есть: %s/%s" % (mid, name))
            continue
        try:
            data, reason = fetch(url)
            if reason:
                skip += 1
                print("  - пропуск (%s): %s" % (reason, title[:50]))
                continue
            if is_luau and not is_text_luau(data):
                err += 1
                print("  ! не текстовый Luau: %s" % title[:50])
                continue
            if not is_luau and not data.startswith(b"PK"):
                err += 1
                print("  ! не ZIP-архив: %s" % title[:50])
                continue
            os.makedirs(dest_dir, exist_ok=True)
            tmp = dest + ".tmp"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, dest)
            ok += 1
            print("  ✓ %s -> files/%s/%s (%.1f КБ)" % (title[:42], mid, name, len(data) / 1024))
        except Exception as e:
            err += 1
            print("  ✗ %s: %s" % (title[:42], e))

    json.dump(lic_cache, open(LICENSES, "w", encoding="utf-8"))
    # копии исходников, у которых пропала открытая лицензия или мод исчез, — убираем
    wanted = {(t[0], t[3]) for t in targets}
    for mid in os.listdir(FILES_DIR):
        d = os.path.join(FILES_DIR, mid)
        for f in os.listdir(d) if os.path.isdir(d) else []:
            if f.endswith("-source.zip") and (mid, f) not in wanted and include_sources:
                os.remove(os.path.join(d, f))
    print("Готово: скачано %d, пропущено %d, ошибок %d" % (ok, skip, err))


if __name__ == "__main__":
    main()
