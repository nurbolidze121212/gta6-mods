"""Сборка сайта для нагрузки: CDN-готовая папка dist/.

Запуск:  python tools/build_site.py
Делает:
  1. Сжимает фото модов (макс. 1600 px) и делает превью t1.webp… (480 px) для карточек и ленты.
  2. Делит каталог: лёгкий js/catalog.js (список) + data/mods/<id>.js (описание, версии, файлы) — грузится только на странице мода.
  3. Ставит версии ?v=<хэш> на css/js, чтобы CDN кэшировал их навсегда.
  4. Собирает dist/ (только то, что нужно посетителям) + _headers с правилами кэша.
Полные данные для инструментов: data/catalog-full.json (создаёт update_catalog.py).
"""
import hashlib
import html as htmllib
import json
import os
import re
import shutil
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
FULL = os.path.join(ROOT, "data", "catalog-full.json")
SITE_ORIGIN = os.environ.get("SITE_URL", "https://gta6-mods.pages.dev").rstrip("/")
sys.stdout.reconfigure(encoding="utf-8")

CAT_NAMES = {
    "en": {
        "loader": "Loaders", "trainer": "Mod menus", "vehicles": "Vehicles", "characters": "Characters",
        "weapons": "Weapons", "gameplay": "Gameplay", "scripts": "Scripts", "graphics": "Graphics",
        "tools": "Tools", "saves": "Saves", "sound": "Audio", "maps": "Maps", "misc": "Misc",
    },
    "ru": {
        "loader": "Загрузчики", "trainer": "Мод-меню", "vehicles": "Транспорт", "characters": "Персонажи",
        "weapons": "Оружие", "gameplay": "Геймплей", "scripts": "Скрипты", "graphics": "Графика",
        "tools": "Программы", "saves": "Сохранения", "sound": "Звук и радио", "maps": "Карты", "misc": "Разное",
    },
}


def load_full():
    if os.path.exists(FULL):
        return json.load(open(FULL, encoding="utf-8"))
    raw = open(os.path.join(ROOT, "js", "catalog.js"), encoding="utf-8").read()
    mods = json.loads(raw.split("=", 1)[1].strip().rstrip(";"))
    if mods and "description" not in mods[0]:
        sys.exit("Нет data/catalog-full.json — запусти сначала tools/update_catalog.py")
    os.makedirs(os.path.dirname(FULL), exist_ok=True)
    json.dump(mods, open(FULL, "w", encoding="utf-8"), ensure_ascii=False)
    return mods


META = os.path.join(ROOT, "data", "img-meta.json")
# как в update_catalog.py: откровенные (но допустимые) моды показываются за вопросом «Тебе есть 18?»
ADULT_SOFT = re.compile(r"intimate|escort|body shape|morph|relove|stripper|strip ?club|breast|lingerie|bikini|body ?kit|weight gain|thicc|seduc|romance|интим|эскорт|стриптиз", re.I)
THUMB_W, THUMB_H = 640, 360  # карточки ~300 px на экранах с плотностью 2x — превью 480 px выглядело мылом


def sharpness(im):
    from PIL import ImageFilter, ImageStat
    g = im.convert("L")
    g.thumbnail((640, 640))
    return round(ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES)).var[0], 1)


def github_preview(m, folder):
    """Нет ни одного нормального фото — берём превью репозитория GitHub (картинка-карточка репозитория)."""
    repo = (m.get("gh") or {}).get("repo")
    if not repo or m["gh"].get("page"):  # page — репозиторий не на GitHub
        return None
    path = os.path.join(folder, "og.webp")
    if not os.path.exists(path):
        try:
            import io
            import urllib.request
            req = urllib.request.Request("https://opengraph.githubassets.com/1/" + repo, headers={"User-Agent": "vice-mods-build"})
            data = urllib.request.urlopen(req, timeout=30).read()
            os.makedirs(folder, exist_ok=True)
            with Image.open(io.BytesIO(data)) as im:
                im.convert("RGB").save(path, "WEBP", quality=82)
        except Exception as e:
            print("  ! превью GitHub", repo, e)
            return None
    return "img/mods/%s/og.webp" % m["id"]


def optimize_images(mods):
    """Сжимает фото, делает превью t<имя>.webp, выкидывает заглушки (около 100x56 px — это размытые
    превью 18+ с libertycity), ставит обложкой самое резкое фото, помечает 18+."""
    meta = json.load(open(META, encoding="utf-8")) if os.path.exists(META) else {}
    saved = 0
    for m in mods:
        folder = os.path.join(ROOT, "img", "mods", m["id"])
        good, tiny = [], 0
        for rel in m.get("images", []):
            path = os.path.join(ROOT, rel)
            if not os.path.exists(path) or os.path.getsize(path) == 0:
                continue
            mark = path + ".opt"
            try:
                if not os.path.exists(mark):
                    before = os.path.getsize(path)
                    with Image.open(path) as im:
                        im = im.convert("RGB")
                        if im.width > 1600:
                            im = im.resize((1600, round(im.height * 1600 / im.width)), Image.LANCZOS)
                        tmp = path + ".tmp"
                        im.save(tmp, "WEBP", quality=80, method=5)
                    if os.path.getsize(tmp) < before:
                        os.replace(tmp, path)
                    else:
                        os.remove(tmp)
                    saved += before - os.path.getsize(path)
                    open(mark, "w").close()
                key = rel.replace("\\", "/")
                mt = int(os.path.getmtime(path))
                if key not in meta or meta[key][3] != mt:
                    with Image.open(path) as im:
                        meta[key] = [im.width, im.height, sharpness(im), mt]
                w, h, sh, _ = meta[key]
                if w * h < 20000:  # заглушка 100x56 (размытое превью 18+ с libertycity)
                    tiny += 1
                    continue
                thumb = os.path.join(folder, "t%s.webp" % os.path.splitext(os.path.basename(path))[0])
                tw = 0
                if os.path.exists(thumb):
                    with Image.open(thumb) as t:
                        tw = t.width
                if tw != THUMB_W:
                    with Image.open(path) as im:
                        im = im.convert("RGB")
                        r = max(THUMB_W / im.width, THUMB_H / im.height)
                        im = im.resize((round(im.width * r), round(im.height * r)), Image.LANCZOS)
                        l, t = (im.width - THUMB_W) // 2, (im.height - THUMB_H) // 2
                        im.crop((l, t, l + THUMB_W, t + THUMB_H)).save(thumb, "WEBP", quality=82, method=5)
                good.append((rel, sh))
            except Exception as e:
                print("  ! фото", rel, e)
        if ADULT_SOFT.search((m.get("name") or "") + " " + (m.get("ru") or "") + " " + (m.get("short") or "")):
            m["adult"] = True
        if tiny and m.get("site") == "libertycity":
            m["adult"] = True  # libertycity размывает только 18+
        if good:
            best = max(range(len(good)), key=lambda i: good[i][1])
            if good[0][1] < 0.45 * good[best][1]:
                good.insert(0, good.pop(best))  # первое фото заметно мутнее — обложкой ставим самое резкое
        m["images"] = [g[0] for g in good]
        if not m["images"]:
            og = github_preview(m, folder)
            if og:
                p = os.path.join(ROOT, og)
                with Image.open(p) as im:
                    im = im.convert("RGB")
                    r = max(THUMB_W / im.width, THUMB_H / im.height)
                    im = im.resize((round(im.width * r), round(im.height * r)), Image.LANCZOS)
                    l, t = (im.width - THUMB_W) // 2, (im.height - THUMB_H) // 2
                    im.crop((l, t, l + THUMB_W, t + THUMB_H)).save(os.path.join(folder, "tog.webp"), "WEBP", quality=82)
                m["images"] = [og]
    json.dump(meta, open(META, "w", encoding="utf-8"), separators=(",", ":"))
    hero = os.path.join(ROOT, "img", "hero")
    for f in os.listdir(hero):
        p = os.path.join(hero, f)
        if f.endswith(".webp") and not os.path.exists(p + ".opt"):
            with Image.open(p) as im:
                im = im.convert("RGB")
                if im.width > 1920:
                    im = im.resize((1920, round(im.height * 1920 / im.width)), Image.LANCZOS)
                im.save(p, "WEBP", quality=78, method=5)
            open(p + ".opt", "w").close()
    print("Фото: сэкономлено %.1f МБ" % (saved / 1e6))


HIDE = {"s4mmydev/the-black-chicken"}  # сборка самой игры, не мод


def load_local():
    p = os.path.join(ROOT, "js", "local-files.js")
    if not os.path.exists(p):
        return {}
    raw = open(p, encoding="utf-8").read()
    return json.loads(raw[raw.index("{"):raw.rindex("}") + 1])


def visible(mods):
    """На сайт идут только моды с прямым файлом: files/ или R2 (js/local-files.js) либо файл GitHub-релиза.
    Скрытые остаются в data/catalog-full.json и сами появятся, когда у них найдётся файл.
    window.SHOW_ALL_MODS = true в js/data.js — собрать все (для проверки)."""
    if re.search(r"SHOW_ALL_MODS\s*=\s*true", open(os.path.join(ROOT, "js", "data.js"), encoding="utf-8").read()):
        return mods, []
    local = load_local()
    out = [m for m in mods if (local.get(m["id"]) or (m.get("gh") or {}).get("main")) and (m.get("gh") or {}).get("repo") not in HIDE]
    print("На сайте: %d модов, скрыто (нет прямого файла): %d" % (len(out), len(mods) - len(out)))
    return out, [m for m in mods if m not in out]


def dedupe(mods):
    """Один и тот же файл под двумя страницами (libertycity + allgta6mods, старая и новая версия) — оставляем одну.
    Возвращает (моды, {id дубля: id оставленного}); порядок выбора не зависит от скачиваний, чтобы адреса не прыгали."""
    rank = {"libertycity": 0, "vgtimes": 1, "github": 2}
    keep, moved = {}, {}
    order = sorted(mods, key=lambda m: m["id"])
    order.sort(key=lambda m: m.get("date") or "", reverse=True)
    order.sort(key=lambda m: rank.get(m.get("site"), 3))
    for m in order:
        url = (m.get("gh") or {}).get("main")
        if url and keep.setdefault(url, m["id"]) != m["id"]:
            moved[m["id"]] = keep[url]
    if moved:
        print("Дубли (тот же файл): скрыто %d" % len(moved))
    return [m for m in mods if m["id"] not in moved], moved


LIGHT_KEYS = ("id", "name", "ru", "category", "author", "date", "downloads", "likes", "votes", "rating", "comments", "site", "url", "size")


def apply_translations(mods):
    """Русский текст для модов без русской версии на источнике (data/translations-ru.json: ru, short, summary).
    Имя мода не переводится, только пояснение; под сводкой — оригинальное описание автора."""
    p = os.path.join(ROOT, "data", "translations-ru.json")
    if not os.path.exists(p):
        return
    tr = json.load(open(p, encoding="utf-8"))
    n = 0
    for m in mods:
        t = tr.get(m["id"])
        if not t:
            continue
        if not m.get("ru"):
            m["ru"] = t.get("ru") or ""
        if t.get("short"):
            m["shortRu"] = t["short"]
        if not m.get("descriptionRu") and t.get("summary"):
            orig = m.get("description") or ""
            m["descriptionRu"] = "<p><b>%s</b></p>" % htmllib.escape(t["summary"]) + (
                '<p class="lang-note">Описание автора (на английском):</p>' + orig if orig else "")
        n += 1
    print("Перевод на русский: %d модов" % n)


def light_entry(m):
    l = {k: m.get(k) for k in LIGHT_KEYS if m.get(k) not in (None, "", [], 0)}
    l["im"] = [os.path.basename(x) for x in m.get("images", [])]
    l["short"] = (m.get("short") or "")[:160]
    if m.get("shortRu"):
        l["shortRu"] = m["shortRu"][:200]
    if m.get("adult"):
        l["adult"] = 1
    if m.get("av"):
        l["av"] = m["av"]
    if m.get("exclusive") or str(m.get("id", "")).startswith("vx-"):
        l["exclusive"] = 1
    return l


def write_hidden(hidden):
    """Скрытые моды — только для окна сбора collect.html (на сайт не попадает)."""
    with open(os.path.join(ROOT, "js", "catalog-hidden.js"), "w", encoding="utf-8") as f:
        f.write("// Генерируется tools/build_site.py — моды без прямого файла, только для collect.html\nwindow.CATALOG_HIDDEN=")
        json.dump([light_entry(m) for m in hidden], f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")


# ложные тревоги ClamAV (sha256 файла): другие антивирусы чисты. Отметки нет ни зелёной, ни красной; новая версия файла проверится заново
CLEARED = {"b5f7274608984a01ebdc3f498f36d09558c1a67c9674f5d53b717cb88d404135"}  # Local-Interactive 7.0.0, VirusTotal 0 из 66 (2027-01-02)


def scan_mark(m, local, scans):
    """Антивирус о файле кнопки «Скачать» (tools/scan_files.py): 1 — вирусов не найдено, строка — имя угрозы, None — не проверен целиком."""
    r = scans.get((local.get(m["id"]) or [(m.get("gh") or {}).get("main")])[0]) or {}
    if r.get("h") in CLEARED:
        return None
    return {"ok": 1, "bad": r.get("t")}.get(r.get("s"))


def mark_scans(mods):
    p = os.path.join(ROOT, "data", "scan-state.json")
    scans, local = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}, load_local()
    for m in mods:
        m["av"] = scan_mark(m, local, scans)


def split_catalog(mods):
    out_dir = os.path.join(ROOT, "data", "mods")
    os.makedirs(out_dir, exist_ok=True)
    keep = set()
    light = []
    for m in mods:
        l = light_entry(m)
        files = (m.get("filesRu") or m.get("files") or [])
        if files:
            l["fn"] = files[0].get("note", "")
            l["fs"] = files[0].get("size", "")
        gh = m.get("gh")
        if gh:
            l["gh"] = {k: gh[k] for k in ("repo", "page") if gh.get(k)}
            if gh.get("main"):
                a = next((x for x in gh["assets"] if x["url"] == gh["main"]), {})
                l["gh"].update({"main": gh["main"], "name": a.get("name", ""), "size": a.get("size", "")})
                if gh.get("source"):
                    l["gh"]["src"] = 1
                else:
                    l["gh"]["tag"] = gh.get("tag", "")
        light.append(l)
        desc_en = m.get("description") or ""
        desc_ru = m.get("descriptionRu") or ""
        detail = {
            "desc_en": desc_en,
            "lang": "ru" if desc_ru and not desc_en else "en",
            "files": m.get("filesRu") or m.get("files") or [],
            "gh": gh,
            "authorSite": m.get("authorSite", ""),
        }
        if desc_ru and desc_ru != desc_en:
            detail["desc_ru"] = desc_ru
        if m.get("install"):
            detail["install_en"] = m["install"]
        if m.get("installRu"):
            detail["install_ru"] = m["installRu"]
        name = m["id"] + ".js"
        keep.add(name)
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
            f.write("window.__mod(%s,%s);\n" % (json.dumps(m["id"]), json.dumps(detail, ensure_ascii=False, separators=(",", ":"))))
    for f in os.listdir(out_dir):
        if f not in keep:
            os.remove(os.path.join(out_dir, f))
    with open(os.path.join(ROOT, "js", "catalog.js"), "w", encoding="utf-8") as f:
        f.write("// Генерируется tools/build_site.py — лёгкий список. Полные данные: data/catalog-full.json\nwindow.CATALOG=")
        json.dump(light, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")
    print("Каталог: js/catalog.js %.0f КБ, %d файлов data/mods/" % (os.path.getsize(os.path.join(ROOT, "js", "catalog.js")) / 1024, len(keep)))


def stamp_index():
    p = os.path.join(ROOT, "index.html")
    s = open(p, encoding="utf-8").read()

    def ver(m):
        rel = m.group(2).lstrip("/")
        path = os.path.join(ROOT, rel)
        h = hashlib.md5(open(path, "rb").read()).hexdigest()[:8] if os.path.exists(path) else "0"
        return '%s="/%s?v=%s"' % (m.group(1), rel, h)
    s = re.sub(r'(src|href)="(/?(?:js|css)/[\w.-]+\.(?:js|css))(?:\?v=\w+)?"', lambda m: ver(m), s)
    open(p, "w", encoding="utf-8").write(s)


def _plain(text, limit=155):
    t = re.sub(r"<[^>]+>", " ", text or "")
    t = htmllib.unescape(re.sub(r"\s+", " ", t)).strip()
    if len(t) > limit:
        t = t[:limit - 1].rsplit(" ", 1)[0].rstrip(".,;:") + "…"
    return t


def _page_html(tpl, lang, rel_path, title, desc, body_html="", og_img="", noindex=False, adult=False, json_ld=None, ru_rel="/ru/"):
    og_img = og_img or SITE_ORIGIN + "/og.jpg"  # общая картинка, чтобы ссылка в чатах была с превью
    en_url = SITE_ORIGIN + rel_path
    ru_url = SITE_ORIGIN + ru_rel
    canon = ru_url if lang == "ru" else en_url
    tags = [
        f'<title>{htmllib.escape(title)}</title>',
        f'<meta name="description" content="{htmllib.escape(desc)}">',
        f'<link rel="canonical" href="{htmllib.escape(canon)}">',
        f'<link rel="alternate" hreflang="en" href="{htmllib.escape(en_url)}">',
        f'<link rel="alternate" hreflang="ru" href="{htmllib.escape(ru_url)}">',
        f'<link rel="alternate" hreflang="x-default" href="{htmllib.escape(en_url)}">',
        '<meta property="og:type" content="website">',
        '<meta property="og:site_name" content="VICE MODS">',
        f'<meta property="og:title" content="{htmllib.escape(title)}">',
        f'<meta property="og:description" content="{htmllib.escape(desc)}">',
        f'<meta property="og:url" content="{htmllib.escape(canon)}">',
        f'<meta name="twitter:card" content="{"summary_large_image" if og_img and not adult else "summary"}">',
        f'<meta name="twitter:title" content="{htmllib.escape(title)}">',
        f'<meta name="twitter:description" content="{htmllib.escape(desc)}">',
    ]
    if og_img and not adult:
        tags.append(f'<meta property="og:image" content="{htmllib.escape(og_img)}">')
        tags.append(f'<meta name="twitter:image" content="{htmllib.escape(og_img)}">')
    if adult:
        tags.append('<meta name="rating" content="adult">')
    if noindex:
        tags.append('<meta name="robots" content="noindex, follow">')
    if json_ld:
        tags.append('<script type="application/ld+json">' + json.dumps(json_ld, ensure_ascii=False, separators=(",", ":")) + '</script>')

    out = re.sub(r'<html lang="[^"]*">', f'<html lang="{lang}">', tpl, count=1)
    out = re.sub(r"<title>.*?</title>", "", out, count=1, flags=re.S)
    out = re.sub(r'<meta name="description" content="[^"]*">', "", out, count=1)
    out = out.replace("</head>", "\n".join(tags) + "\n</head>", 1)
    if adult:  # AdSense запрещает рекламу рядом с контентом 18+
        out = re.sub(r'<script async src="https://pagead2\.googlesyndication\.com[^>]*></script>\n?', "", out, count=1)
    if body_html:
        out = out.replace('<main id="app" class="wrap"></main>', f'<main id="app" class="wrap">{body_html}</main>', 1)
    return out


def _write_page(rel_file, content):
    path = os.path.join(DIST, rel_file.lstrip("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


GUIDE_PATH = {
    "en": {"best": "/guides/best-gta-6-mods/", "install": "/guides/how-to-install-gta-6-mods/", "fix": "/guides/gta-6-mods-not-working/", "vodkanews": "/guides/gta-6-vodka-github-removed/",
           "cars": "/guides/gta-6-car-mods/", "menu": "/guides/gta-6-mod-menu/",
           "graphics": "/guides/gta-6-graphics-mods/", "scripts": "/guides/gta-6-scripts/",
           "vodka": "/guides/gta-6-vodka-mods/", "larp": "/guides/gta-6-larp-mods/", "ps5": "/guides/gta-6-ps5-mods/",
           "coop": "/guides/gta-6-multiplayer-coop-mods/", "save": "/guides/gta-6-save-editor/", "radio": "/guides/gta-6-radio-music-mods/"},
    "ru": {"best": "/ru/guides/luchshie-mody-gta-6/", "install": "/ru/guides/kak-ustanovit-mody-gta-6/", "fix": "/ru/guides/mody-gta-6-ne-rabotayut/", "vodkanews": "/ru/guides/vodka-gta-6-udalili-github/",
           "cars": "/ru/guides/mashiny-gta-6/", "menu": "/ru/guides/mod-menyu-gta-6/",
           "graphics": "/ru/guides/grafika-gta-6/", "scripts": "/ru/guides/skripty-gta-6/",
           "vodka": "/ru/guides/mody-gta-6-vodka/", "larp": "/ru/guides/mody-gta-6-larp/", "ps5": "/ru/guides/mody-gta-6-ps5/",
           "coop": "/ru/guides/gta-6-onlayn-kooperativ/", "save": "/ru/guides/sohraneniya-gta-6/", "radio": "/ru/guides/radio-muzyka-gta-6/"},
}
# Тематические гайды: категория каталога + свой текст (запросы «GTA 6 car mods», «GTA 6 mod menu»)
TOPIC = {
    "cars": {"cat": "vehicles",
             "en": ("GTA 6 Car Mods — Real Cars Download | VICE MODS", "Download GTA 6 car mods: real-life cars, exclusive Lexus LX570 Hamann and BMW M3 G80, car spawners and tuning. Free, direct downloads.",
                    "GTA 6 car mods", "Real-life cars, spawners, tuning and car menus for GTA 6 (GTA VI) story mode. The Lexus LX570 Hamann and BMW M3 G80 2022 were ported to GTA 6 by VICE MODS. Each mod page has screenshots, files and install notes.",
                    "All GTA 6 car mods"),
             "ru": ("Машины для GTA 6 — моды реальных авто скачать | VICE MODS", "Моды машин для GTA 6: реальные авто, эксклюзивные Lexus LX570 Hamann и BMW M3 G80, спавнеры и тюнинг. Бесплатно, прямое скачивание.",
                    "Моды машин для GTA 6", "Реальные машины, спавнеры, тюнинг и меню машин для сюжетного режима GTA 6 (GTA VI). Lexus LX570 Hamann и BMW M3 G80 2022 перенесены в GTA 6 командой VICE MODS. На странице каждого мода — скриншоты, файлы и инструкция.",
                    "Все моды машин GTA 6")},
    "menu": {"cat": "trainer",
             "en": ("GTA 6 Mod Menu — Trainers Download | VICE MODS", "Download a GTA 6 mod menu or trainer: Grand Theft Menu, ViceX, Viper and more for story mode. Free, direct downloads and install guide.",
                    "GTA 6 mod menus and trainers", "Mod menus and trainers for GTA 6 (GTA VI) story mode: spawn cars and characters, change weather and time, god mode and more. Most need the VISE loader; the menu opens with F4 or Insert.",
                    "All GTA 6 mod menus"),
             "ru": ("Мод-меню GTA 6 — трейнеры скачать | VICE MODS", "Скачать мод-меню и трейнеры для GTA 6: Grand Theft Menu, ViceX, Viper и другие для сюжетки. Бесплатно, прямое скачивание и инструкция.",
                    "Мод-меню и трейнеры GTA 6", "Мод-меню и трейнеры для сюжетного режима GTA 6 (GTA VI): спавн машин и персонажей, погода и время, бессмертие и многое другое. Большинству нужен загрузчик VISE; меню открывается на F4 или Insert.",
                    "Все мод-меню GTA 6")},
    "graphics": {"cat": "graphics",
                 "en": ("GTA 6 Graphics Mods & FPS Boost | VICE MODS", "GTA 6 graphics mods: 60 FPS patches, HDR, visual fixes and optimization for PC runners. Free, direct downloads and install guide.",
                        "GTA 6 graphics mods and FPS boost", "Graphics and performance mods for GTA 6 (GTA VI): 60 FPS patches, HDR, visual fixes, weather and optimization. Test one at a time and keep a backup of your runner folder.",
                        "All GTA 6 graphics mods"),
                 "ru": ("Графика GTA 6 — моды и повышение FPS | VICE MODS", "Моды графики для GTA 6: патчи на 60 FPS, HDR, исправления картинки и оптимизация для раннеров на ПК. Бесплатно, прямое скачивание и инструкция.",
                        "Моды графики и FPS для GTA 6", "Моды на графику и производительность GTA 6 (GTA VI): патчи 60 FPS, HDR, исправления картинки, погода и оптимизация. Ставь по одному и держи копию папки раннера.",
                        "Все моды графики GTA 6")},
    "scripts": {"cat": "scripts",
                "en": ("GTA 6 Scripts — Luau & ASI Mods Download | VICE MODS", "Download GTA 6 scripts: Luau scripts for VISE and ASI plugins that add gameplay, HUD, jobs and features to story mode. Free, direct downloads.",
                       "GTA 6 scripts", "Scripts add new gameplay to GTA 6 (GTA VI) story mode: HUD tweaks, jobs, police, phone apps and more. Most are Luau scripts for the VISE loader (scripts folder) or .asi plugins (plugins folder).",
                       "All GTA 6 scripts"),
                "ru": ("Скрипты GTA 6 — моды Luau и ASI скачать | VICE MODS", "Скачать скрипты для GTA 6: скрипты Luau для VISE и плагины ASI, которые добавляют геймплей, интерфейс, работы и новые функции в сюжетку. Бесплатно, прямое скачивание.",
                       "Скрипты для GTA 6", "Скрипты добавляют новый геймплей в сюжетный режим GTA 6 (GTA VI): интерфейс, работы, полиция, приложения в телефоне и многое другое. Большинство — скрипты Luau для загрузчика VISE (папка scripts) или плагины .asi (папка plugins).",
                       "Все скрипты GTA 6")},
    # Подборки по запросам из подсказок Google: match ищет в названии и кратком описании мода
    "vodka": {"match": r"\bvodka\b",
              "en": ("GTA 6 VODKA Mods — Download | VICE MODS", "Mods that name VODKA as a supported GTA 6 PC runner: trainers, performance tools, radio and co-op. Direct downloads.",
                     "GTA 6 mods for VODKA", "Every mod here names the VODKA runner in its title or description. Check the VODKA version on the mod page: some mods support only certain versions.", "VODKA mods"),
              "ru": ("Моды GTA 6 для VODKA — скачать | VICE MODS", "Моды GTA 6, в которых заявлена поддержка VODKA: трейнеры, производительность, радио, кооператив. Прямое скачивание.",
                     "Моды GTA 6 для VODKA", "Здесь моды, где раннер VODKA указан в названии или описании. Проверь версию VODKA на странице мода: некоторые моды работают только с определёнными версиями.", "Моды для VODKA")},
    "larp": {"match": r"\blarp|larpcity",
             "en": ("GTA 6 LARP (LarpCity) Mods — Download | VICE MODS", "Mods that name larp / LarpCity as a supported GTA 6 PC runner: mod menus, maps, radio and tools. Direct downloads.",
                    "GTA 6 mods for LARP (LarpCity)", "Every mod here names larp or LarpCity in its title or description. larp has several builds, so check on the mod page which one the author tested.", "LARP mods"),
             "ru": ("Моды GTA 6 для LARP (LarpCity) — скачать | VICE MODS", "Моды GTA 6, в которых заявлена поддержка larp / LarpCity: мод-меню, карты, радио и программы. Прямое скачивание.",
                    "Моды GTA 6 для LARP (LarpCity)", "Здесь моды, где larp или LarpCity указан в названии или описании. У larp несколько сборок, поэтому посмотри на странице мода, на какой его проверял автор.", "Моды для LARP")},
    "ps5": {"match": r"\bps5\b",
            "en": ("GTA 6 PS5 Mods and Mod Menu: Jailbreak or Not | VICE MODS", "GTA 6 mods that name PS5: patches, mod menus and save tools. Read first: do GTA 6 PS5 mods need a jailbreak?",
                   "GTA 6 PS5 mods and mod menus", "Do GTA 6 PS5 mods need a jailbreak? Mods that run on the console itself are payloads for jailbroken PS5 systems, so they do not work on a regular PS5. Without a jailbreak you can still use some save editors: their authors say they change money in a story save with no jailbreak. The mod page says which type it is.", "PS5 mods and tools"),
            "ru": ("Моды GTA 6 на PS5: с джейлбрейком и без | VICE MODS", "Моды GTA 6, в которых указана PS5: патчи, мод-меню и работа с сохранениями. Нужен ли джейлбрейк для модов на PS5?",
                   "Моды GTA 6 на PS5 и мод-меню", "Нужен ли джейлбрейк? Моды, которые запускаются на самой консоли, это payload'ы для PS5 с джейлбрейком, на обычной PS5 они не работают. Без джейлбрейка остаются некоторые редакторы сохранений: по словам авторов, они меняют деньги в сюжетном сохранении и на обычной PS5. Тип указан на странице мода.", "Моды и программы для PS5")},
    "coop": {"match": r"multiplayer|co-?op\b|мультиплеер|кооператив",
             "en": ("GTA 6 Multiplayer and Co-op Mods | VICE MODS", "GTA 6 multiplayer and co-op mods for PC: play with friends over a local network, split screen or your own server.",
                    "GTA 6 multiplayer and co-op mods", "These are fan-made mods, not official GTA Online. Some use one PC with a shared screen, others connect players over a network or a self-hosted server. Everyone usually needs the same version of the mod.", "Multiplayer and co-op mods"),
             "ru": ("GTA 6 по сети с друзьями: моды на кооператив | VICE MODS", "Моды GTA 6 для игры с друзьями на ПК: кооператив, локальная сеть, общий экран и свои серверы.",
                    "GTA 6 по сети: моды на кооператив и мультиплеер", "Это фанатские моды, а не официальный GTA Online. Одни работают на одном ПК с общим экраном, другие соединяют игроков по сети или через свой сервер. Обычно всем нужна одинаковая версия мода.", "Моды для игры с друзьями")},
    "save": {"match": r"\bsaves?[ -](editor|manager|transfer|to|game|file)|save editor|saves? between|editor for story saves|менеджер сохранений|редактор сохранений", "cat": "saves",
             "en": ("GTA 6 Save Editor, Save Files and Transfer | VICE MODS", "GTA 6 save tools: save editors, backup managers, save files and moving a story save between PS5, Xbox and PC.",
                    "GTA 6 save editors, save files and transfer tools", "Edit a story save, keep several saves or move one between platforms. Copy your original save to another folder first: a broken edit cannot be undone without a backup.", "Save tools"),
             "ru": ("Сохранения GTA 6: скачать, перенести, изменить | VICE MODS", "Программы для сохранений GTA 6: редакторы, резервные копии, готовые сохранения и перенос между PS5, Xbox и ПК.",
                    "Сохранения GTA 6: скачать, перенести, изменить", "Здесь можно найти редактор сохранений, программу для резервных копий или перенести прохождение на другую платформу. Сначала скопируй своё сохранение в другую папку: без копии неудачную правку не отменить.", "Программы и файлы сохранений")},
    "radio": {"match": r"spotify|\bradio\b|радио|youtube music|apple music", "skip": r"subtitle|bilingual|patrol|mod loader|leonida patch|leonidacue|completionist",
              "en": ("GTA 6 Radio Mods: Spotify and Your Own Music | VICE MODS", "GTA 6 radio mods: play Spotify, YouTube Music, Apple Music or your own files on the in-game car radio.",
                     "GTA 6 radio mods: Spotify and your own music", "Play your own music on the GTA 6 car radio. Mods differ in the service they support and the runner they need, so check both on the mod page.", "Radio and music mods"),
              "ru": ("Своя музыка и Spotify в GTA 6: моды на радио | VICE MODS", "Моды на радио GTA 6: Spotify, YouTube Music, VK Музыка, Apple Music или свои файлы прямо в машине.",
                     "Своя музыка в GTA 6: моды на радио", "Включи свою музыку в машине в GTA 6. Моды отличаются сервисом и раннером, поэтому проверь и то и другое на странице мода.", "Моды на радио и музыку")},
}
GT = {
    "en": {
        "best_title": "Best GTA 6 Mods — Top Downloads | VICE MODS",
        "best_desc": "The most downloaded GTA 6 mods on VICE MODS, ranked, with direct downloads and install notes.",
        "best_h1": "Best GTA 6 mods",
        "best_p": "Ranked by downloads on VICE MODS. Ties go to likes, then to the newest release. Every mod has its own page with screenshots, version files and install notes.",
        "best_top": "<b>Top pick:</b> the exclusive GTA 6 CarPack from VICE MODS: a Lexus LX570 Hamann and a BMW M3 G80 2022, available only here.",
        "best_h2": "Top {n} GTA 6 mods",
        "best_need": 'Many of these need the VISE loader. Read the <a href="{install}">install guide</a> before your first download.',
        "best_cats": "Browse by category:",
        "excl": "exclusive",
        "inst_title": "How to Install GTA 6 Mods — Step by Step | VICE MODS",
        "inst_desc": "Step by step: back up, loader, where files go, safety checks and FAQ for installing GTA 6 mods on PC.",
        "inst_h1": "How to install GTA 6 mods",
        "inst_p": "GTA 6 modding is early, and steps differ from mod to mod. Use this as the general path and treat each mod's own readme as the final word. Mods target game build 1.0.2.1 (story mode). On PC they run through a runner such as VIctory, larp / LarpCity, VODKA, Darner, Foxhound or OceanDrive. PS5 mods are payloads for jailbroken consoles and use different steps.",
        "steps_h": "Installing step by step",
        "steps": [
            ("Check the build and the runner.", "Make sure the mod says it supports game build 1.0.2.1 and which runner it needs."),
            ("Make a backup.", "Copy your runner folder somewhere safe before you change anything. If a mod breaks the game, you can restore it in a minute."),
            ("Scan the download.", "Scan the archive with your antivirus before you extract it. On VICE MODS a shield badge next to a version shows its VirusTotal result: green means clean."),
            ("Install the loader if the mod needs it.", "Many catalog mods need the VISE loader (ViceHook.dll is bundled inside). Put the VISE files in the runner folder, next to the runner exe."),
            ("Put files where the mod says.", "In the runner folder: <code>plugins\\</code> for .asi mods (with their .ini), <code>scripts\\</code> for .luau scripts, <code>mods\\</code> for game file replacements and <code>mods\\stream\\</code> for models and textures. Some packs ship their own installer: run it and follow its steps. Never put files into the game's own files folder."),
            ("Start the game and test.", "Launch the game. The VISE menu opens with F4 or Insert. Check that the mod works before you add the next one."),
            ("Remove a mod.", "Delete its files from the same folders. If the game still misbehaves, restore your backup."),
        ],
        "faq_h": "FAQ",
        "faq": [
            ("Where can I download GTA 6 mods safely?", "Use the Download button on VICE MODS or the author's GitHub release linked on the mod page. Do not download from links in chats, comments or video descriptions."),
            ("Do mods work online?", "No. Mods are for story mode only. Do not use them in online modes."),
            ("Why doesn't the mod menu open?", "VISE must be next to the runner exe. The hotkeys are F4 or Insert."),
            ("The game crashes after I installed a mod. What now?", "Remove mods one by one from plugins and scripts. Check that the mod supports game build 1.0.2.1."),
            ("Do I need to change the game files?", "Usually not. Most mods live in the runner folder. Mods that replace game files say so in their readme."),
            ("Why is the first launch slow?", "Shaders are compiling. Give it a moment."),
        ],
        "safety_h": "Safety tips",
        "safety": [
            "Scan every archive with antivirus before you extract it.",
            "Never run an .exe from a source you do not trust.",
            "Keep a copy of your runner folder.",
            "Be wary of \"cheat\" downloads, key generators and paid versions of free mods.",
        ],
        "cats_h": "Browse by category:",
    },
    "ru": {
        "best_title": "Лучшие моды GTA 6 — топ скачиваний | VICE MODS",
        "best_desc": "Самые скачиваемые моды GTA 6 на VICE MODS: рейтинг, прямое скачивание и инструкции по установке.",
        "best_h1": "Лучшие моды GTA 6",
        "best_p": "Рейтинг по числу скачиваний на VICE MODS. При равенстве — по лайкам, затем по дате выхода. У каждого мода своя страница со скриншотами, версиями файлов и инструкцией.",
        "best_top": "<b>Лучший выбор:</b> эксклюзивный CarPack от VICE MODS — Lexus LX570 Hamann и BMW M3 G80 2022, доступны только здесь.",
        "best_h2": "Топ-{n} модов GTA 6",
        "best_need": 'Многим из них нужен загрузчик VISE. Перед первой установкой прочитай <a href="{install}">инструкцию по установке</a>.',
        "best_cats": "Смотреть по категориям:",
        "excl": "эксклюзив",
        "inst_title": "Как установить моды GTA 6 — пошагово | VICE MODS",
        "inst_desc": "Пошагово: копия папки, загрузчик, куда класть файлы, проверка безопасности и ответы на вопросы про установку модов GTA 6 на ПК.",
        "inst_h1": "Как установить моды GTA 6",
        "inst_p": "Моддинг GTA 6 только начинается, и шаги у разных модов отличаются. Ниже — общий порядок, а главная инструкция — в самом моде. Моды рассчитаны на сборку игры 1.0.2.1 (сюжетный режим). На ПК они работают через раннер: VIctory, larp / LarpCity, VODKA, Darner, Foxhound или OceanDrive. Моды для PS5 — это payload'ы для консоли с джейлбрейком, шаги там другие.",
        "steps_h": "Установка по шагам",
        "steps": [
            ("Проверь сборку и раннер.", "Убедись, что мод поддерживает сборку игры 1.0.2.1, и узнай, какой раннер ему нужен."),
            ("Сделай копию.", "Скопируй папку раннера в надёжное место до любых изменений. Если мод сломает игру, откатиться получится за минуту."),
            ("Проверь файл антивирусом.", "Просканируй архив до распаковки. На VICE MODS значок щита у версии мода показывает проверку VirusTotal: зелёный — чисто."),
            ("Поставь загрузчик, если он нужен.", "Многим модам из каталога нужен загрузчик VISE (ViceHook.dll уже внутри). Положи файлы VISE в папку раннера, рядом с его exe."),
            ("Клади файлы туда, куда указано.", "В папке раннера: <code>plugins\\</code> — моды .asi (с их .ini), <code>scripts\\</code> — скрипты .luau, <code>mods\\</code> — замена игровых файлов, а модели и текстуры — в <code>mods\\stream\\</code>. Некоторые наборы ставятся своим установщиком: запусти его и иди по его шагам. Не клади файлы в папку с игровыми файлами."),
            ("Запусти игру и проверь.", "Меню VISE открывается клавишами F4 или Insert. Проверь мод, прежде чем ставить следующий."),
            ("Удали мод.", "Удали его файлы из тех же папок. Если игра работает неправильно, восстанови копию."),
        ],
        "faq_h": "Вопросы и ответы",
        "faq": [
            ("Где безопасно скачать моды GTA 6?", "Используй кнопку «Скачать» на VICE MODS или релиз автора на GitHub, ссылка на него есть на странице мода. Не качай файлы по ссылкам из чатов, комментариев и описаний роликов."),
            ("Работают ли моды онлайн?", "Нет. Моды только для сюжетного режима. Не используй их в онлайн-режимах."),
            ("Почему не открывается мод-меню?", "VISE должен лежать рядом с exe раннера. Клавиши: F4 или Insert."),
            ("Игра вылетает после установки мода. Что делать?", "Убирай моды по одному из plugins и scripts. Проверь, что мод поддерживает сборку 1.0.2.1."),
            ("Нужно ли менять файлы игры?", "Обычно нет: большинство модов живут в папке раннера. Если мод заменяет файлы игры, это написано в его инструкции."),
            ("Почему первый запуск долгий?", "Компилируются шейдеры. Просто подожди."),
        ],
        "safety_h": "Безопасность",
        "safety": [
            "Проверяй каждый архив антивирусом до распаковки.",
            "Не запускай .exe из источников, которым не доверяешь.",
            "Держи копию папки раннера.",
            "Осторожно с «читами», генераторами ключей и платными версиями бесплатных модов.",
        ],
        "cats_h": "Смотреть по категориям:",
    },
}


def _cat_links(lang):
    pre = "/ru" if lang == "ru" else ""
    return " · ".join(f'<a href="{pre}/c/{c}/">{htmllib.escape(n)}</a>' for c, n in CAT_NAMES[lang].items())


_is_ex = lambda m: bool(m.get("exclusive")) or str(m["id"]).startswith("vx-")
_bad = lambda m: isinstance(m.get("av"), str)  # антивирус нашёл угрозу: в подборки не берём, проверенные ставим первыми


# Категории так, как их ищут: (заголовок EN, вводный текст EN, заголовок RU, вводный текст RU)
CAT_SEO = {
    "loader": ("GTA 6 Mod Loaders and Script Hooks", "A mod loader is the first thing to install: it runs .asi plugins and .luau scripts in GTA 6 story mode. Most mods in the catalog need one of these.",
               "Загрузчики модов для GTA 6", "Загрузчик ставят первым: он запускает плагины .asi и скрипты .luau в сюжетном режиме GTA 6. Без него большинство модов из каталога не работает."),
    "trainer": ("GTA 6 Mod Menus and Trainers", "Mod menus and trainers for GTA 6 story mode, sorted by downloads. Each page lists the supported platform and what else you need to install.",
                "Мод-меню и трейнеры для GTA 6", "Мод-меню и трейнеры для сюжетного режима GTA 6, самые скачиваемые сверху. На странице мода указано, для какой платформы он сделан и что нужно поставить ещё."),
    "vehicles": ("GTA 6 Car Mods", "Car mods for GTA 6: real cars, garages, parking and dealerships. The Lexus LX570 Hamann and BMW M3 G80 pack is here too.",
                 "Моды на машины для GTA 6", "Моды на машины для GTA 6: реальные автомобили, гаражи, стоянки и автосалоны. Здесь же пак с Lexus LX570 Hamann и BMW M3 G80."),
    "characters": ("GTA 6 Character and Skin Mods", "Character mods for GTA 6: skins, outfits, model swaps and animations for story mode.",
                   "Моды на персонажей и скины для GTA 6", "Моды на персонажей для GTA 6: скины, одежда, замена моделей и анимации для сюжетного режима."),
    "weapons": ("GTA 6 Weapon Mods", "Weapon mods for GTA 6: new guns, shooting and handling changes for story mode.",
                "Моды на оружие для GTA 6", "Моды на оружие для GTA 6: новые стволы, изменения стрельбы и обращения с оружием в сюжетном режиме."),
    "gameplay": ("GTA 6 Gameplay Mods", "Gameplay mods for GTA 6 that change how story mode plays: new activities, rules and mechanics.",
                 "Геймплейные моды для GTA 6", "Геймплейные моды для GTA 6 меняют сюжетный режим: новые занятия, правила и механики."),
    "scripts": ("GTA 6 Script Mods (Luau, ASI)", "Script mods for GTA 6: .luau scripts and .asi plugins that add new features to story mode. Install a loader first.",
                "Скрипты для GTA 6 (Luau, ASI)", "Скрипты для GTA 6: файлы .luau и плагины .asi, которые добавляют новые возможности в сюжетный режим. Сначала поставьте загрузчик."),
    "graphics": ("GTA 6 Graphics and FPS Mods", "Graphics mods for GTA 6: visual fixes, weather, HDR and performance tweaks. Install one at a time and keep a backup.",
                 "Моды на графику и FPS для GTA 6", "Моды на графику для GTA 6: исправления картинки, погода, HDR и оптимизация. Ставьте по одному и держите резервную копию."),
    "tools": ("GTA 6 Modding Tools", "Tools for GTA 6 modding: archive explorers, editors and utilities for players and mod authors.",
              "Программы для модов GTA 6", "Программы для моддинга GTA 6: просмотр архивов, редакторы и утилиты для игроков и авторов модов."),
    "saves": ("GTA 6 Save Files and Save Editors", "Save files and save tools for GTA 6 story mode. Back up your own save before you replace it.",
              "Сохранения для GTA 6", "Сохранения и программы для работы с ними в сюжетном режиме GTA 6. Перед заменой сделайте копию своего сохранения."),
    "sound": ("GTA 6 Sound and Radio Mods", "Sound mods for GTA 6: radio stations, your own music and audio replacements.",
              "Моды на звук и радио для GTA 6", "Моды на звук для GTA 6: радиостанции, своя музыка в машине и замена звуков."),
    "maps": ("GTA 6 Map Mods", "Map mods for GTA 6: new locations, open interiors and map tools for story mode.",
             "Моды на карты для GTA 6", "Моды на карту для GTA 6: новые места, открытые интерьеры и инструменты для карты в сюжетном режиме."),
    "misc": ("Other GTA 6 Mods", "GTA 6 mods that do not fit the other categories.",
             "Другие моды для GTA 6", "Моды для GTA 6, которые не подошли к другим категориям."),
}


def _best_picks(mods, n=10):
    """Эксклюзив VICE MODS первым, дальше по скачиваниям (лайки, дата — при равенстве). 18+ не берём."""
    rest = sorted((m for m in mods if not m.get("adult") and not _is_ex(m) and not _bad(m)),
                  key=lambda m: (m.get("av") == 1, m.get("downloads") or 0, m.get("likes") or 0, m.get("date") or ""), reverse=True)
    return ([m for m in mods if _is_ex(m)][:1] + rest)[:n]


def _mod_list(mods, lang, n, desc=False):
    """Статичный список ссылок на моды (для главной и категорий), самые скачиваемые сверху."""
    pre = "/ru" if lang == "ru" else ""
    top = sorted((m for m in mods if not m.get("adult")), key=lambda m: (_is_ex(m), m.get("downloads") or 0), reverse=True)[:n]
    li = []
    for m in top:
        name = ((m.get("ru") or m.get("name")) if lang == "ru" else (m.get("name") or m.get("ru"))) or m["id"]
        short = _plain(m.get("shortRu") if lang == "ru" and m.get("shortRu") else m.get("short"), 160) if desc else ""
        li.append(f'<li><a href="{pre}/mod/{htmllib.escape(m["id"])}/">{htmllib.escape(name.strip())}</a>{" " + htmllib.escape(short) if short else ""}</li>')
    return f'<ul class="guide-list">{"".join(li)}</ul>'


def _home_body(mods, lang):
    pre = "/ru" if lang == "ru" else ""
    ex = [m for m in mods if _is_ex(m)]
    cats = "".join(f'<li><a href="{pre}/c/{c}/">{htmllib.escape(n)}</a></li>' for c, n in CAT_NAMES[lang].items())
    if lang == "ru":
        head = ('<h1>Моды GTA 6 — скачать бесплатно</h1><p>VICE MODS — каталог модов для GTA 6 (GTA VI): мод-меню, трейнеры, '
                'загрузчики, машины, персонажи и скрипты для ПК и PS5. Прямое скачивание, инструкции, обновление каждые 3 часа.</p>'
                '<h2>Реальные машины в GTA 6</h2><p>Машины, которые VICE MODS перенёс в GTA 6.</p>')
        g = (f'<h2>Гайды</h2><ul><li><a href="{GUIDE_PATH["ru"]["best"]}">Лучшие моды GTA 6</a></li>'
             f'<li><a href="{GUIDE_PATH["ru"]["install"]}">Как установить моды GTA 6</a></li>'
             f'<li><a href="{GUIDE_PATH["ru"]["fix"]}">Моды GTA 6 не работают: что делать</a></li>'
             + "".join(f'<li><a href="{GUIDE_PATH["ru"][k]}">{htmllib.escape(TOPIC[k]["ru"][2])}</a></li>' for k in TOPIC) + '</ul>')
        return f'<article class="guide">{head}{_mod_list(ex, lang, 10)}<h2>Категории</h2><ul>{cats}</ul>{g}<h2>Популярные моды</h2>{_mod_list(mods, lang, 30)}</article>'
    head = ('<h1>GTA 6 Mods — Free Download</h1><p>VICE MODS is a catalog of GTA 6 (GTA VI) mods: mod menus, trainers, loaders, '
            'cars, characters and scripts for PC and PS5. Direct downloads, install guides, updated every 3 hours.</p>'
            '<h2>Real cars in GTA 6</h2><p>Cars ported to GTA 6 by VICE MODS.</p>')
    g = (f'<h2>Guides</h2><ul><li><a href="{GUIDE_PATH["en"]["best"]}">Best GTA 6 mods</a></li>'
         f'<li><a href="{GUIDE_PATH["en"]["install"]}">How to install GTA 6 mods</a></li>'
         f'<li><a href="{GUIDE_PATH["en"]["fix"]}">GTA 6 mods not working: fixes</a></li>'
         + "".join(f'<li><a href="{GUIDE_PATH["en"][k]}">{htmllib.escape(TOPIC[k]["en"][2])}</a></li>' for k in TOPIC) + '</ul>')
    return f'<article class="guide">{head}{_mod_list(ex, lang, 10)}<h2>Categories</h2><ul>{cats}</ul>{g}<h2>Popular mods</h2>{_mod_list(mods, lang, 30)}</article>'


def _guide_best(mods, lang):
    """Гайд «Лучшие моды» (порядок — _best_picks)."""
    t, pre = GT[lang], ("/ru" if lang == "ru" else "")
    is_ex = _is_ex
    picks = _best_picks(mods)
    names, items = [], []
    for m in picks:
        name = ((m.get("ru") or m.get("name")) if lang == "ru" else (m.get("name") or m.get("ru"))) or m["id"]
        names.append(name)
        short = _plain(m.get("shortRu") if lang == "ru" and m.get("shortRu") else m.get("short"), 160)
        tag = f' <span class="tag">{t["excl"]}</span>' if is_ex(m) else ""
        items.append(f'<li><a href="{pre}/mod/{htmllib.escape(m["id"])}/"><b>{htmllib.escape(name)}</b></a>{tag}'
                     f'<br><small>{htmllib.escape(CAT_NAMES[lang].get(m.get("category"), ""))}</small> {htmllib.escape(short)}</li>')
    body = (f'<article class="guide"><h1>{htmllib.escape(t["best_h1"])}</h1><p>{htmllib.escape(t["best_p"])}</p><p>{t["best_top"]}</p>'
            f'<h2>{htmllib.escape(t["best_h2"].format(n=len(picks)))}</h2><ol class="guide-list">{"".join(items)}</ol>'
            f'<p>{t["best_need"].format(install=GUIDE_PATH[lang]["install"])}</p>'
            f'<p>{htmllib.escape(t["best_cats"])} {_cat_links(lang)}</p></article>')
    jld = {"@context": "https://schema.org", "@type": "ItemList", "name": t["best_h1"], "numberOfItems": len(picks),
           "itemListElement": [{"@type": "ListItem", "position": i, "name": nm, "url": SITE_ORIGIN + f"{pre}/mod/{m['id']}/"}
                               for i, (m, nm) in enumerate(zip(picks, names), 1)]}
    return body, jld


def _guide_topic(mods, lang, key):
    """Тематический гайд: эксклюзивы первыми, дальше по скачиваниям внутри категории TOPIC[key]."""
    tp, t, pre = TOPIC[key], TOPIC[key][lang], ("/ru" if lang == "ru" else "")
    txt = lambda m: " ".join(str(m.get(k) or "") for k in ("name", "ru", "short", "shortRu"))
    hit = lambda m: m.get("category") == tp.get("cat") or ("match" in tp and re.search(
        tp["match"], txt(m), re.I) and not ("skip" in tp and re.search(tp["skip"], txt(m), re.I)))
    picks = sorted((m for m in mods if hit(m) and not m.get("adult") and not _bad(m)),
                   key=lambda m: (_is_ex(m), m.get("av") == 1, m.get("downloads") or 0, m.get("likes") or 0), reverse=True)[:40]
    names, items = [], []
    for m in picks:
        name = ((m.get("ru") or m.get("name")) if lang == "ru" else (m.get("name") or m.get("ru"))) or m["id"]
        names.append(name)
        short = _plain(m.get("shortRu") if lang == "ru" and m.get("shortRu") else m.get("short"), 160)
        tag = f' <span class="tag">{GT[lang]["excl"]}</span>' if _is_ex(m) else ""
        items.append(f'<li><a href="{pre}/mod/{htmllib.escape(m["id"])}/"><b>{htmllib.escape(name)}</b></a>{tag} {htmllib.escape(short)}</li>')
    body = (f'<article class="guide"><h1>{htmllib.escape(t[2])}</h1><p>{htmllib.escape(t[3])}</p>'
            f'<h2>{htmllib.escape(t[4])} ({len(picks)})</h2><ol class="guide-list">{"".join(items)}</ol>'
            f'<p>{GT[lang]["best_need"].format(install=GUIDE_PATH[lang]["install"])}</p>'
            f'<p>{" · ".join(f"""<a href="{GUIDE_PATH[lang][k]}">{htmllib.escape(TOPIC[k][lang][4])}</a>""" for k in TOPIC if k != key)}</p>'
            f'<p>{htmllib.escape(GT[lang]["best_cats"])} {_cat_links(lang)}</p></article>')
    jld = {"@context": "https://schema.org", "@type": "ItemList", "name": t[2], "numberOfItems": len(picks),
           "itemListElement": [{"@type": "ListItem", "position": i, "name": nm, "url": SITE_ORIGIN + f"{pre}/mod/{m['id']}/"}
                               for i, (m, nm) in enumerate(zip(picks, names), 1)]}
    return body, jld


def _guide_install(lang):
    """Гайд «Как установить»: шаги (HowTo) и вопросы (FAQPage) — тексты в GT, JSON-LD из тех же строк."""
    t = GT[lang]
    steps = "".join(f"<li><b>{htmllib.escape(h)}</b> {s}</li>" for h, s in t["steps"])
    faq = "".join(f"<h3>{htmllib.escape(q)}</h3><p>{htmllib.escape(a)}</p>" for q, a in t["faq"])
    safety = "".join(f"<li>{htmllib.escape(x)}</li>" for x in t["safety"])
    body = (f'<article class="guide"><h1>{htmllib.escape(t["inst_h1"])}</h1><p>{htmllib.escape(t["inst_p"])}</p>'
            f'<h2>{htmllib.escape(t["steps_h"])}</h2><ol class="steps">{steps}</ol>'
            f'<h2>{htmllib.escape(t["safety_h"])}</h2><ul>{safety}</ul>'
            f'<h2>{htmllib.escape(t["faq_h"])}</h2>{faq}'
            f'<p>{htmllib.escape(t["cats_h"])} {_cat_links(lang)}</p></article>')
    jld = {"@context": "https://schema.org", "@graph": [
        {"@type": "HowTo", "name": t["inst_h1"], "description": t["inst_desc"],
         "step": [{"@type": "HowToStep", "position": i, "name": h, "text": _plain(s, 1000)} for i, (h, s) in enumerate(t["steps"], 1)]},
        {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in t["faq"]]},
    ]}
    return body, jld


# Гайд «моды не работают»: (title, description, h1, вступление, [(симптом, что делать)], ссылка на установку)
FIX = {
    "en": ("GTA 6 Crashing or Mods Not Working — Fixes | VICE MODS", "GTA 6 mods not working, menu not opening or the game crashing after a mod? Check the build, loader, folders and hotkeys step by step.",
           "GTA 6 crashing or mods not working: how to fix it", "Most problems come from four things: the wrong game build, a missing loader, files in the wrong folder or two mods in conflict. Find your symptom below. Everything here is about story mode on PC.",
           [("The mod does nothing", "Open the mod page and check three things: the game build (most mods target 1.0.2.1), the runner it was made for, and the loader it needs. Then check the folder: .asi files go to plugins, .luau scripts go to scripts, models and textures go to mods\\stream inside the runner folder."),
            ("The mod menu does not open", "Press F4, then Insert: these are the VISE hotkeys. Other menus use their own key, which is listed in the mod's readme. If nothing opens, check that the VISE files are next to the runner exe and not inside a subfolder."),
            ("The game crashes at launch", "Remove the mod you added last and start the game again. If it still crashes, move everything out of plugins and scripts, then put mods back one at a time until the crash returns. The last one you added is the cause."),
            ("The game crashes after an update", "A mod made for an older build can stop working when the game or the runner changes. Look for a new version on the mod page and remove the old files before you install it."),
            ("Mods work alone but not together", "Two mods that replace the same file or use the same hotkey can conflict. Keep one of them, or change the hotkey in the mod's .ini file if it has one."),
            ("The antivirus deletes the file", "Do not turn the antivirus off. Check the VirusTotal badge on the mod page and download the file only from that page or from the author's GitHub. If the file is flagged by many engines, do not install it."),
            ("The first launch is very slow", "Shaders are compiling. Wait a few minutes; the next launch should be faster."),
            ("Nothing helps", "Restore the backup of your runner folder and check that the game starts without mods. If the clean game does not start, the mod is not the cause.")],
           "Installing for the first time? Read the step-by-step guide:", "How to install GTA 6 mods"),
    "ru": ("GTA 6 вылетает или моды не работают — что делать | VICE MODS", "Не работают моды GTA 6, не открывается меню или игра вылетает после мода? Проверь по шагам сборку, загрузчик, папки и клавиши.",
           "GTA 6 вылетает или моды не работают: что делать", "Чаще всего причин четыре: не та сборка игры, нет загрузчика, файлы лежат не в той папке или два мода мешают друг другу. Найди свою проблему ниже. Всё это про сюжетный режим на ПК.",
           [("Мод установлен, но ничего не происходит", "Открой страницу мода и проверь три вещи: сборку игры (большинство модов рассчитано на 1.0.2.1), раннер, под который сделан мод, и нужный загрузчик. Потом проверь папку раннера: файлы .asi лежат в plugins, скрипты .luau в scripts, модели и текстуры в mods\\stream."),
            ("Не открывается мод-меню", "Нажми F4, потом Insert: это клавиши VISE. У других меню своя клавиша, она указана в инструкции мода. Если не открывается ничего, проверь, что файлы VISE лежат рядом с exe раннера, а не во вложенной папке."),
            ("Игра вылетает при запуске", "Убери последний установленный мод и запусти игру снова. Если вылет остался, вынеси всё из plugins и scripts и возвращай моды по одному, пока вылет не повторится. Виноват тот, который ты вернул последним."),
            ("Игра вылетает после обновления", "Мод для старой сборки может перестать работать, когда обновилась игра или раннер. Посмотри новую версию на странице мода и удали старые файлы перед установкой."),
            ("По отдельности моды работают, а вместе нет", "Моды мешают друг другу, если заменяют один и тот же файл или используют одну клавишу. Оставь один из них или поменяй клавишу в файле .ini, если он есть у мода."),
            ("Антивирус удаляет файл", "Не отключай антивирус. Посмотри значок VirusTotal на странице мода и качай файл только оттуда или с GitHub автора. Если файл не нравится сразу многим антивирусам, не ставь его."),
            ("Первый запуск очень долгий", "Компилируются шейдеры. Подожди несколько минут, следующий запуск должен быть быстрее."),
            ("Ничего не помогло", "Верни копию папки раннера и проверь, запускается ли игра без модов. Если чистая игра не запускается, дело не в моде.")],
           "Ставишь моды впервые? Вот пошаговая инструкция:", "Как установить моды GTA 6"),
}


# Новость об удалении VODKA: только факты и моды, без ссылок на сборки
VODKA_NEWS = {
    "en": ("VODKA for GTA 6 Removed from GitHub: What Happened | VICE MODS", "The VODKA repository for GTA 6 was removed from GitHub after a DMCA notice on December 22, 2026. What is known and what happens to mods.",
           "VODKA for GTA 6 was removed from GitHub: what happened", "On December 22, 2026 the repository of VODKA, one of the best-known unofficial GTA 6 builds for PC, was blocked on GitHub after a DMCA notice from Take-Two. Here is what is known so far.",
           [("What exactly was removed", "According to LibertyCity, about 2,441 repositories were taken down. Besides VODKA, the list includes FurrVI Launcher, VIMP, FasterMP, AmericasM, ReVIved-MP and ViceM."),
            ("Will VODKA development continue?", "The gta6newspc channel and LibertyCity report that the authors plan to keep working. There are no guarantees that the project will stay available."),
            ("Do mods for VODKA still work?", "The takedown does not change files you already have. Mods in our catalog are separate files by other authors. We checked the download links on December 23 and they worked. If an author's file disappears, the mod is hidden from the catalog."),
            ("Can I download VODKA on VICE MODS?", "No. We host mods, not game files or PC builds. Be careful with re-uploads in chats and on unknown sites: after a takedown they are an easy way to spread malware.")],
           "New to modding? Read the step-by-step guide:", "How to install GTA 6 mods"),
    "ru": ("VODKA для GTA 6 удалили с GitHub: что случилось | VICE MODS", "Репозиторий VODKA для GTA 6 удалили с GitHub по жалобе DMCA 22 декабря 2026. Что известно и что будет с модами.",
           "VODKA для GTA 6 удалили с GitHub: что случилось", "22 декабря 2026 года репозиторий VODKA, одной из самых известных неофициальных сборок GTA 6 для ПК, заблокировали на GitHub по жалобе Take-Two (DMCA). Вот что известно на сейчас.",
           [("Что именно удалили", "По данным LibertyCity, удалено около 2441 репозитория. Кроме VODKA, в списке FurrVI Launcher, VIMP, FasterMP, AmericasM, ReVIved-MP и ViceM."),
            ("Будет ли VODKA развиваться дальше?", "Канал gta6newspc и LibertyCity пишут, что авторы собираются продолжать работу. Гарантий, что проект останется доступен, нет."),
            ("Работают ли моды для VODKA?", "Удаление с GitHub не меняет файлы, которые у тебя уже есть. Моды в нашем каталоге — отдельные файлы других авторов. Мы проверили ссылки на скачивание 23 декабря, они работали. Если файл автора пропадёт, мод исчезнет из каталога."),
            ("Можно ли скачать VODKA на VICE MODS?", "Нет. У нас моды, а не файлы игры и не сборки для ПК. Осторожно с перезаливами в чатах и на незнакомых сайтах: после удаления под их видом легко распространять вирусы.")],
           "Ставишь моды впервые? Вот пошаговая инструкция:", "Как установить моды GTA 6"),
}


def _guide_fix(lang, data=None):
    t = (data or FIX)[lang]
    qa = "".join(f"<h2>{htmllib.escape(q)}</h2><p>{htmllib.escape(a)}</p>" for q, a in t[4])
    body = (f'<article class="guide"><h1>{htmllib.escape(t[2])}</h1><p>{htmllib.escape(t[3])}</p>{qa}'
            f'<p>{htmllib.escape(t[5])} <a href="{GUIDE_PATH[lang]["install"]}">{htmllib.escape(t[6])}</a></p>'
            f'<p>{" · ".join(f"""<a href="{GUIDE_PATH[lang][k]}">{htmllib.escape(TOPIC[k][lang][4])}</a>""" for k in TOPIC)}</p>'
            f'<p>{htmllib.escape(GT[lang]["cats_h"])} {_cat_links(lang)}</p></article>')
    jld = {"@context": "https://schema.org", "@type": "FAQPage",
           "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in t[4]]}
    return body, jld


def build_seo_pages(mods):
    tpl = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    meta = json.load(open(META, encoding="utf-8")) if os.path.exists(META) else {}
    sitemap_entries = []

    def add_pair(rel_path, lastmod, en_meta, ru_meta, en_body="", ru_body="", og_img="", adult=False, json_en=None, json_ru=None, noindex=False, ru_rel=None):
        ru_rel = ru_rel or ("/ru" + rel_path if rel_path != "/" else "/ru/")
        en_file = "index.html" if rel_path == "/" else rel_path.strip("/") + "/index.html"
        ru_file = ru_rel.strip("/") + "/index.html"
        _write_page(en_file, _page_html(tpl, "en", rel_path, en_meta[0], en_meta[1], en_body, og_img, noindex, adult, json_en, ru_rel))
        _write_page(ru_file, _page_html(tpl, "ru", rel_path, ru_meta[0], ru_meta[1], ru_body, og_img, noindex, adult, json_ru, ru_rel))
        if not noindex:
            sitemap_entries.append((rel_path, lastmod, ru_rel))

    # Главная. Organization.sameAs связывает бренд VICE MODS с соцсетями — поиск по нику ведёт на сайт
    same_as = ["https://www.tiktok.com/@obasaizu", "https://t.me/vicemods_gta6","https://github.com/nurbolidze121212/gta6-mods"]
    org = {"@context": "https://schema.org", "@graph": [
        {"@type": "Organization", "@id": SITE_ORIGIN + "/#org", "name": "VICE MODS", "alternateName": ["GTA 6 Mods", "VICE MODS GTA 6"],
         "url": SITE_ORIGIN + "/", "sameAs": same_as},
        {"@type": "WebSite", "@id": SITE_ORIGIN + "/#site", "name": "VICE MODS", "alternateName": "GTA 6 Mods", "url": SITE_ORIGIN + "/",
         "publisher": {"@id": SITE_ORIGIN + "/#org"},
         "potentialAction": {"@type": "SearchAction", "target": SITE_ORIGIN + "/search/?q={q}", "query-input": "required name=q"}},
    ]}
    add_pair(
        "/", "",
        ("VICE MODS — GTA 6 Mods Download (GTA VI)", "GTA 6 mods catalog: mod menus, trainers, loaders, cars, characters, scripts. Instant direct downloads and install guides."),
        ("VICE MODS — моды GTA 6 скачать (GTA VI)", "Каталог модов GTA 6: мод-меню, трейнеры, загрузчики, машины, персонажи, скрипты. Прямое скачивание и инструкции."),
        _home_body(mods, "en"), _home_body(mods, "ru"), json_en=org, json_ru=org,
    )
    # Категории: статичный список модов, чтобы страница не была пустой для поисковика (SPA рисует свою поверх)
    for cid in CAT_NAMES["en"]:
        in_cat = [m for m in mods if m.get("category") == cid]
        cnt = len(in_cat)
        h_en, p_en, h_ru, p_ru = CAT_SEO[cid]
        add_pair(
            f"/c/{cid}/", "",
            (f"{h_en} — Free Download | VICE MODS", _plain(p_en)),
            (f"{h_ru} — скачать бесплатно | VICE MODS", _plain(p_ru)),
            f'<h1>{htmllib.escape(h_en)}</h1><p>{htmllib.escape(p_en)}</p><p>{cnt} mods in this category.</p>' + _mod_list(in_cat, "en", 60, desc=True) + f'<p>{_cat_links("en")}</p>',
            f'<h1>{htmllib.escape(h_ru)}</h1><p>{htmllib.escape(p_ru)}</p><p>Модов в категории: {cnt}.</p>' + _mod_list(in_cat, "ru", 60, desc=True) + f'<p>{_cat_links("ru")}</p>',
        )
    # Новости, гайд, эксклюзивы
    add_pair("/news/", "",
             ("GTA VI Mod News | VICE MODS", "Latest GTA VI mods, updates, and trending releases on VICE MODS."),
             ("Новости модов GTA VI | VICE MODS", "Новые моды, обновления и хиты дня для GTA VI на VICE MODS."),
             "<h1>GTA VI Mod News</h1>", "<h1>Новости модов GTA VI</h1>")
    add_pair("/guide/", "",
             ("How to Install GTA VI Mods | VICE MODS", "Step-by-step guide to installing VISE loader, .asi plugins, .luau scripts, and car mods for GTA VI."),
             ("Как ставить моды GTA VI | VICE MODS", "Пошаговая инструкция по установке загрузчика VISE, плагинов .asi, скриптов .luau и машин для GTA VI."),
             "<h1>How to install GTA VI mods</h1>", "<h1>Как ставить моды GTA VI</h1>",
             noindex=True)  # дубль гайда /guides/how-to-install-gta-6-mods/ — в поиск идёт только он
    add_pair("/exclusive/", "",
             ("Exclusive GTA 6 Car Mods — only on VICE MODS", "Real-life car mods for GTA 6 you can only download on VICE MODS: Lexus LX570 Hamann, BMW M3 G80 and more."),
             ("Эксклюзивные машины для GTA 6 — только на VICE MODS", "Моды реальных машин для GTA 6, которые можно скачать только на VICE MODS: Lexus LX570 Hamann, BMW M3 G80 и другие."),
             "<h1>Exclusive GTA 6 car mods — only on VICE MODS</h1><p>Real cars ported to GTA 6 by VICE MODS. The original Lexus LX570 model for GTA V is by AlexeyHIT.</p>" + _mod_list([m for m in mods if _is_ex(m)], "en", 20),
             "<h1>Эксклюзивные машины для GTA 6 — только на VICE MODS</h1><p>Реальные машины, которые VICE MODS перенёс в GTA 6. Исходная модель Lexus LX570 для GTA V — AlexeyHIT.</p>" + _mod_list([m for m in mods if _is_ex(m)], "ru", 20))
    # Гайды для поиска «best GTA 6 mods» и «how to install GTA 6 mods» (свои slug в RU)
    gb_en, gb_ru = _guide_best(mods, "en"), _guide_best(mods, "ru")
    add_pair(GUIDE_PATH["en"]["best"], "", (GT["en"]["best_title"], GT["en"]["best_desc"]), (GT["ru"]["best_title"], GT["ru"]["best_desc"]),
             gb_en[0], gb_ru[0], json_en=gb_en[1], json_ru=gb_ru[1], ru_rel=GUIDE_PATH["ru"]["best"])
    gi_en, gi_ru = _guide_install("en"), _guide_install("ru")
    add_pair(GUIDE_PATH["en"]["install"], "", (GT["en"]["inst_title"], GT["en"]["inst_desc"]), (GT["ru"]["inst_title"], GT["ru"]["inst_desc"]),
             gi_en[0], gi_ru[0], json_en=gi_en[1], json_ru=gi_ru[1], ru_rel=GUIDE_PATH["ru"]["install"])
    gf_en, gf_ru = _guide_fix("en"), _guide_fix("ru")
    add_pair(GUIDE_PATH["en"]["fix"], "", FIX["en"][:2], FIX["ru"][:2],
             gf_en[0], gf_ru[0], json_en=gf_en[1], json_ru=gf_ru[1], ru_rel=GUIDE_PATH["ru"]["fix"])
    gv_en, gv_ru = _guide_fix("en", VODKA_NEWS), _guide_fix("ru", VODKA_NEWS)
    add_pair(GUIDE_PATH["en"]["vodkanews"], "", VODKA_NEWS["en"][:2], VODKA_NEWS["ru"][:2],
             gv_en[0], gv_ru[0], json_en=gv_en[1], json_ru=gv_ru[1], ru_rel=GUIDE_PATH["ru"]["vodkanews"])
    for key in TOPIC:
        g_en, g_ru = _guide_topic(mods, "en", key), _guide_topic(mods, "ru", key)
        add_pair(GUIDE_PATH["en"][key], "", TOPIC[key]["en"][:2], TOPIC[key]["ru"][:2],
                 g_en[0], g_ru[0], json_en=g_en[1], json_ru=g_ru[1], ru_rel=GUIDE_PATH["ru"][key])
    # Полный список: без своей страницы Cloudflare отдавал бы его с кодом 404
    add_pair("/all/", "",
             ("All GTA 6 Mods — Free Download | VICE MODS", "Full list of GTA 6 (GTA VI) mods: mod menus, cars, characters, scripts, graphics and tools. Free, direct downloads."),
             ("Все моды GTA 6 — скачать бесплатно | VICE MODS", "Полный список модов GTA 6 (GTA VI): мод-меню, машины, персонажи, скрипты, графика и программы. Бесплатно, прямое скачивание."),
             "<h1>All GTA 6 mods</h1>" + _mod_list(mods, "en", len(mods)) + f'<p>{_cat_links("en")}</p>',
             "<h1>Все моды GTA 6</h1>" + _mod_list(mods, "ru", len(mods)) + f'<p>{_cat_links("ru")}</p>')
    # Страницы noindex
    for slug, t_en, t_ru in (
        ("search", "Search | VICE MODS", "Поиск | VICE MODS"),
        ("author", "Mods by author | VICE MODS", "Моды автора | VICE MODS"),
        ("profile", "Profile | VICE MODS", "Профиль | VICE MODS"),
        ("upload", "Upload mod | VICE MODS", "Загрузить мод | VICE MODS"),
        ("admin", "Moderation | VICE MODS", "Модерация | VICE MODS"),
        ("library", "My library | VICE MODS", "Моя коллекция | VICE MODS"),
    ):
        add_pair(f"/{slug}/", "", (t_en, ""), (t_ru, ""), noindex=True)

    # Страницы модов
    for m in mods:
        mid = m["id"]
        rel = f"/mod/{mid}/"
        name_en = (m.get("name") or m.get("ru") or mid).strip()
        name_ru = (m.get("ru") or name_en).strip()
        desc_en = _plain(m.get("description") or m.get("short") or "", 155)
        desc_ru = _plain(m.get("descriptionRu") or m.get("description") or m.get("short") or "", 155)
        imgs = m.get("images") or []
        og_img = (SITE_ORIGIN + "/" + imgs[0].lstrip("/")) if imgs else ""
        adult = bool(m.get("adult"))
        img_tag = ""
        if imgs:
            dims = meta.get(imgs[0].replace("\\", "/"))
            wh = f' width="{dims[0]}" height="{dims[1]}"' if dims else ""
            img_tag = f'<img src="/{htmllib.escape(imgs[0].lstrip("/"))}" alt="{htmllib.escape(name_en)}" fetchpriority="high"{wh}>'
        body_en = f'<article><h1 class="mod-h1">{htmllib.escape(name_en)}</h1>{img_tag}<div class="desc">{m.get("description") or htmllib.escape(m.get("short") or "")}</div></article>'
        body_ru = f'<article><h1 class="mod-h1">{htmllib.escape(name_ru)}</h1>{img_tag}<div class="desc">{m.get("descriptionRu") or m.get("description") or htmllib.escape(m.get("short") or "")}</div></article>'
        os_str = "PS5" if re.search(r"\bps5\b", (name_en + " " + (m.get("short") or "")), re.I) else "Windows"
        jld_base = {
            "@context": "https://schema.org",
            "@type": "SoftwareApplication",
            "applicationCategory": "GameApplication",
            "operatingSystem": os_str,
            "author": {"@type": "Person", "name": m.get("author") or "Unknown"},
        }
        if m.get("date"):
            jld_base["datePublished"] = m["date"][:10]
        if og_img and not adult:
            jld_base["image"] = og_img
        json_en = dict(jld_base, name=name_en, description=desc_en, url=SITE_ORIGIN + rel)
        json_ru = dict(jld_base, name=name_ru, description=desc_ru, url=SITE_ORIGIN + "/ru" + rel)
        add_pair(
            rel, (m.get("date") or "")[:10],
            (seo_title(name_en, "GTA 6 Mod Download"), desc_en),
            (seo_title(name_ru, "скачать мод GTA 6"), desc_ru),
            body_en, body_ru, og_img=og_img, adult=adult, json_en=json_en, json_ru=json_ru,
        )

    # 404.html (двуязычная, noindex)
    body_404 = '<div class="empty"><b>404 — Page not found / Страница не найдена</b><a class="btn" href="/">EN Home</a> <a class="btn" href="/ru/" style="margin-left:8px">RU Главная</a></div>'
    _write_page("404.html", _page_html(tpl, "en", "/", "404 — VICE MODS", "Page not found", body_404, noindex=True))

    # sitemap.xml
    sm = ['<?xml version="1.0" encoding="UTF-8"?>',
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for rel, lm, ru_rel in sitemap_entries:
        en_u = SITE_ORIGIN + rel
        ru_u = SITE_ORIGIN + ru_rel
        for loc in (en_u, ru_u):
            sm.append(f'<url><loc>{htmllib.escape(loc)}</loc>'
                      + (f'<lastmod>{lm}</lastmod>' if lm else '')
                      + f'<xhtml:link rel="alternate" hreflang="en" href="{htmllib.escape(en_u)}"/>'
                      + f'<xhtml:link rel="alternate" hreflang="ru" href="{htmllib.escape(ru_u)}"/>'
                      + f'<xhtml:link rel="alternate" hreflang="x-default" href="{htmllib.escape(en_u)}"/></url>')
    sm.append("</urlset>")
    _write_page("sitemap.xml", "\n".join(sm) + "\n")

    # robots.txt
    # ИИ-поисковики пускаем явно: у бота со своей группой правила "*" не действуют, поэтому /api/ закрываем и им
    ai_bots = ("GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "Claude-User",
               "PerplexityBot", "Perplexity-User", "Google-Extended", "Applebot-Extended", "Bingbot", "YandexBot")
    robots = "".join(f"User-agent: {b}\n" for b in ai_bots) + "Allow: /\nDisallow: /api/\n\n"
    _write_page("robots.txt", robots + f"User-agent: *\nAllow: /\nDisallow: /api/\n\nSitemap: {SITE_ORIGIN}/sitemap.xml\n")

    # llms.txt — краткая карта сайта для ИИ-ассистентов (llmstxt.org)
    S = SITE_ORIGIN
    top = "\n".join(f"- [{(m.get('name') or m.get('ru') or m['id']).strip()}]({S}/mod/{m['id']}/): "
                    f"{_plain(m.get('short') or m.get('description') or '', 140)}" for m in _best_picks(mods))
    cats = "\n".join(f"- [{n}]({S}/c/{c}/)" for c, n in CAT_NAMES["en"].items())
    _write_page("llms.txt", f"""# VICE MODS

> VICE MODS ({S}) is a free catalog of GTA 6 (GTA VI) mods: mod menus, trainers, script loaders, vehicles, characters, weapons and gameplay mods for PC and PS5. Every mod has its own page with screenshots, versions, install instructions and a direct download. Updated automatically every 3 hours. English and Russian ({S}/ru/).

Exclusive: the VICE MODS CarPack (Lexus LX570 Hamann + BMW M3 G80) is available only on {S}/mod/vx-carpack-lx570-m3/

## Guides
- [Best GTA 6 mods]({S}/guides/best-gta-6-mods/): ranked top mods by downloads
- [How to install GTA 6 mods]({S}/guides/how-to-install-gta-6-mods/): step-by-step install, safety tips, FAQ
- [Лучшие моды GTA 6]({S}/ru/guides/luchshie-mody-gta-6/)
- [Как установить моды GTA 6]({S}/ru/guides/kak-ustanovit-mody-gta-6/)

## Top mods
{top}

## Categories
{cats}

## Optional
- [All mods]({S}/all/)
- [News]({S}/news/)
- [Sitemap]({S}/sitemap.xml)
""")
    print("SEO: %d URL в sitemap.xml (%d пар EN/RU), SITE_ORIGIN=%s" % (len(sitemap_entries) * 2, len(sitemap_entries), SITE_ORIGIN))


HEADERS = """/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()
  X-Frame-Options: DENY
  Strict-Transport-Security: max-age=31536000; includeSubDomains
  Cross-Origin-Opener-Policy: same-origin-allow-popups
  Content-Security-Policy-Report-Only: default-src 'self'; base-uri 'self'; object-src 'none'; form-action 'self'; frame-ancestors 'none'; script-src 'self' 'unsafe-inline' https:; connect-src 'self' https:; frame-src https:; img-src 'self' data: blob: https:; style-src 'self' 'unsafe-inline' https://accounts.google.com; font-src 'self' data: https:
/ad
  ! X-Frame-Options
  X-Frame-Options: SAMEORIGIN
/ad.html
  ! X-Frame-Options
  X-Frame-Options: SAMEORIGIN
/
  Cache-Control: public, max-age=300, stale-while-revalidate=86400
/index.html
  Cache-Control: public, max-age=300, stale-while-revalidate=86400
/ru/*
  Cache-Control: public, max-age=300, stale-while-revalidate=86400
/mod/*
  Cache-Control: public, max-age=300, stale-while-revalidate=86400
/c/*
  Cache-Control: public, max-age=300, stale-while-revalidate=86400
/news/*
  Cache-Control: public, max-age=300, stale-while-revalidate=86400
/guide/*
  Cache-Control: public, max-age=300, stale-while-revalidate=86400
/exclusive/*
  Cache-Control: public, max-age=300, stale-while-revalidate=86400
/guides/*
  Cache-Control: public, max-age=300, stale-while-revalidate=86400
/css/*
  Cache-Control: public, max-age=31536000, immutable
/js/*
  Cache-Control: public, max-age=31536000, immutable
/img/*
  Cache-Control: public, max-age=2592000, stale-while-revalidate=86400
/data/*
  Cache-Control: public, max-age=3600, stale-while-revalidate=86400
/files/*
  Cache-Control: public, max-age=31536000, immutable
"""


def seo_title(name, tail):
    """Заголовок для Google: до ~60 символов видно в выдаче — короткое имя мода (до « — »/скобок) + ключевые слова."""
    short = re.split(r"\s[—–|]\s|\s\(|\s\[", name or "")[0].strip() or name
    if len(short) > 40:
        short = short[:40].rsplit(" ", 1)[0]
    return f"{short} — {tail} | VICE MODS"


def write_redirects(moved):
    """Автор — одна страница на всех (список рисует app.js); страницы дублей ведут на оставленный мод."""
    lines = ["/author/* /author/ 200", "/ru/author/* /ru/author/ 200"]
    for old, new in sorted(moved.items()):
        lines = [f"/mod/{old}/* /mod/{new}/ 302", f"/ru/mod/{old}/* /ru/mod/{new}/ 302"] + lines
    open(os.path.join(DIST, "_redirects"), "w", encoding="utf-8").write("\n".join(lines) + "\n")


def build_dist(mods, moved):
    ids = {m["id"] for m in mods}
    if os.path.exists(DIST):
        shutil.rmtree(DIST)
    os.makedirs(DIST)
    base_ignore = shutil.ignore_patterns("*.opt", "*.tmp", "catalog-full.json", "catalog-hidden.js", "*-state.json", "img-meta.json",
                                         "licenses.json", "uploads-files.json", "r2-index.json")  # служебные файлы на сайт не идут
    mods_img = os.path.normcase(os.path.join(ROOT, "img", "mods"))

    def ignore(d, names):
        skip = set(base_ignore(d, names))
        if os.path.normcase(d) == mods_img:
            skip |= {n for n in names if n not in ids}  # фото скрытых модов на сайт не идут
        return skip
    for item in ("index.html", "css", "js", "img", "data", "files"):
        src = os.path.join(ROOT, item)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(DIST, item), ignore=ignore)
        elif os.path.exists(src):
            shutil.copy2(src, DIST)
    root_extra = os.path.join(ROOT, "root")  # файлы в корень сайта: подтверждение Google/Bing, ключ IndexNow, ads.txt
    if os.path.isdir(root_extra):
        for f in os.listdir(root_extra):
            shutil.copy2(os.path.join(root_extra, f), DIST)
    build_seo_pages(mods)
    open(os.path.join(DIST, "_headers"), "w", encoding="utf-8").write(HEADERS)
    write_redirects(moved)
    big = []
    total = 0
    count = 0
    for d, _, fs in os.walk(DIST):
        for f in fs:
            sz = os.path.getsize(os.path.join(d, f))
            total += sz
            count += 1
            if sz > 25 * 1024 * 1024:
                big.append(os.path.relpath(os.path.join(d, f), DIST))
    print("dist/: %d файлов, %.1f МБ" % (count, total / 1e6))
    if count >= 18000:
        print("  ! ВНИМАНИЕ: файлов %d — приближаемся к лимиту Cloudflare Pages (20 000)!" % count)
    if big:
        print("  ! больше 25 МБ (Cloudflare Pages не примет, нужен R2):", *big, sep="\n    ")


if __name__ == "__main__":
    mods = load_full()
    optimize_images(mods)
    apply_translations(mods)
    mods, hidden = visible(mods)
    mods, moved = dedupe(mods)
    mark_scans(mods)
    write_hidden(hidden)
    split_catalog(mods)
    stamp_index()
    build_dist(mods, moved)
