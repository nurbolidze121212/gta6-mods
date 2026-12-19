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
    if not repo:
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


def visible(mods):
    """На сайт идут только моды с прямым файлом: files/ или R2 (js/local-files.js) либо файл GitHub-релиза.
    Скрытые остаются в data/catalog-full.json и сами появятся, когда у них найдётся файл.
    window.SHOW_ALL_MODS = true в js/data.js — собрать все (для проверки)."""
    if re.search(r"SHOW_ALL_MODS\s*=\s*true", open(os.path.join(ROOT, "js", "data.js"), encoding="utf-8").read()):
        return mods, []
    local = {}
    p = os.path.join(ROOT, "js", "local-files.js")
    if os.path.exists(p):
        raw = open(p, encoding="utf-8").read()
        local = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
    out = [m for m in mods if local.get(m["id"]) or (m.get("gh") or {}).get("main")]
    print("На сайте: %d модов, скрыто (нет прямого файла): %d" % (len(out), len(mods) - len(out)))
    return out, [m for m in mods if m not in out]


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
    if m.get("exclusive") or str(m.get("id", "")).startswith("vx-"):
        l["exclusive"] = 1
    return l


def write_hidden(hidden):
    """Скрытые моды — только для окна сбора collect.html (на сайт не попадает)."""
    with open(os.path.join(ROOT, "js", "catalog-hidden.js"), "w", encoding="utf-8") as f:
        f.write("// Генерируется tools/build_site.py — моды без прямого файла, только для collect.html\nwindow.CATALOG_HIDDEN=")
        json.dump([light_entry(m) for m in hidden], f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")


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
            l["gh"] = {"repo": gh["repo"]}
            if gh.get("main"):
                a = next((x for x in gh["assets"] if x["url"] == gh["main"]), {})
                l["gh"].update({"main": gh["main"], "name": a.get("name", ""), "size": a.get("size", "")})
                if gh.get("source"):
                    l["gh"]["src"] = 1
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


def _page_html(tpl, lang, rel_path, title, desc, body_html="", og_img="", noindex=False, adult=False, json_ld=None):
    en_url = SITE_ORIGIN + rel_path
    ru_url = SITE_ORIGIN + ("/ru" + rel_path if rel_path != "/" else "/ru/")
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
    if body_html:
        out = out.replace('<main id="app" class="wrap"></main>', f'<main id="app" class="wrap">{body_html}</main>', 1)
    return out


def _write_page(rel_file, content):
    path = os.path.join(DIST, rel_file.lstrip("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def build_seo_pages(mods):
    tpl = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    meta = json.load(open(META, encoding="utf-8")) if os.path.exists(META) else {}
    sitemap_entries = []

    def add_pair(rel_path, lastmod, en_meta, ru_meta, en_body="", ru_body="", og_img="", adult=False, json_en=None, json_ru=None, noindex=False):
        en_file = "index.html" if rel_path == "/" else rel_path.strip("/") + "/index.html"
        ru_file = "ru/index.html" if rel_path == "/" else "ru/" + rel_path.strip("/") + "/index.html"
        _write_page(en_file, _page_html(tpl, "en", rel_path, en_meta[0], en_meta[1], en_body, og_img, noindex, adult, json_en))
        _write_page(ru_file, _page_html(tpl, "ru", rel_path, ru_meta[0], ru_meta[1], ru_body, og_img, noindex, adult, json_ru))
        if not noindex:
            sitemap_entries.append((rel_path, lastmod))

    # Главная
    add_pair(
        "/", "",
        ("VICE MODS — GTA VI Mods", "GTA VI mods catalog: trainers, loaders, cars, characters, scripts. Instant direct downloads and install guides."),
        ("VICE MODS — моды для GTA VI", "Каталог модов для GTA VI: трейнеры, загрузчики, машины, персонажи, скрипты. Прямое скачивание и инструкции."),
    )
    # Категории
    for cid in CAT_NAMES["en"]:
        cnt = sum(1 for m in mods if m.get("category") == cid)
        cn_en, cn_ru = CAT_NAMES["en"][cid], CAT_NAMES["ru"][cid]
        add_pair(
            f"/c/{cid}/", "",
            (f"{cn_en} mods for GTA VI | VICE MODS", f"Download {cnt} {cn_en.lower()} mods for GTA VI. Direct downloads and install guides."),
            (f"Моды «{cn_ru}» для GTA VI | VICE MODS", f"Скачать {cnt} модов категории «{cn_ru}» для GTA VI. Прямое скачивание и инструкции."),
            f'<h1>{htmllib.escape(cn_en)}</h1>', f'<h1>{htmllib.escape(cn_ru)}</h1>',
        )
    # Новости, гайд, эксклюзивы
    add_pair("/news/", "",
             ("GTA VI Mod News | VICE MODS", "Latest GTA VI mods, updates, and trending releases on VICE MODS."),
             ("Новости модов GTA VI | VICE MODS", "Новые моды, обновления и хиты дня для GTA VI на VICE MODS."),
             "<h1>GTA VI Mod News</h1>", "<h1>Новости модов GTA VI</h1>")
    add_pair("/guide/", "",
             ("How to Install GTA VI Mods | VICE MODS", "Step-by-step guide to installing VISE loader, .asi plugins, .luau scripts, and car mods for GTA VI."),
             ("Как ставить моды GTA VI | VICE MODS", "Пошаговая инструкция по установке загрузчика VISE, плагинов .asi, скриптов .luau и машин для GTA VI."),
             "<h1>How to install GTA VI mods</h1>", "<h1>Как ставить моды GTA VI</h1>")
    add_pair("/exclusive/", "",
             ("Exclusive VICE MODS Cars | VICE MODS", "Custom real-life car models made exclusively for VICE MODS. Direct downloads for GTA VI."),
             ("Эксклюзивные машины VICE MODS | VICE MODS", "Авторские модели реальных машин для GTA VI, сделанные специально для VICE MODS."),
             "<h1>Exclusive VICE MODS Cars</h1>", "<h1>Эксклюзивные машины VICE MODS</h1>")
    # Страницы noindex
    for slug, t_en, t_ru in (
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
    for rel, lm in sitemap_entries:
        en_u = SITE_ORIGIN + rel
        ru_u = SITE_ORIGIN + ("/ru" + rel if rel != "/" else "/ru/")
        for loc in (en_u, ru_u):
            sm.append(f'<url><loc>{htmllib.escape(loc)}</loc>'
                      + (f'<lastmod>{lm}</lastmod>' if lm else '')
                      + f'<xhtml:link rel="alternate" hreflang="en" href="{htmllib.escape(en_u)}"/>'
                      + f'<xhtml:link rel="alternate" hreflang="ru" href="{htmllib.escape(ru_u)}"/>'
                      + f'<xhtml:link rel="alternate" hreflang="x-default" href="{htmllib.escape(en_u)}"/></url>')
    sm.append("</urlset>")
    _write_page("sitemap.xml", "\n".join(sm) + "\n")

    # robots.txt
    _write_page("robots.txt", f"User-agent: *\nAllow: /\nDisallow: /api/\nSitemap: {SITE_ORIGIN}/sitemap.xml\n")
    print("SEO: %d URL в sitemap.xml (%d пар EN/RU), SITE_ORIGIN=%s" % (len(sitemap_entries) * 2, len(sitemap_entries), SITE_ORIGIN))


HEADERS = """/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()
  X-Frame-Options: DENY
  Strict-Transport-Security: max-age=31536000; includeSubDomains
  Cross-Origin-Opener-Policy: same-origin-allow-popups
  Content-Security-Policy-Report-Only: default-src 'self'; base-uri 'self'; object-src 'none'; form-action 'self'; frame-ancestors 'none'; script-src 'self' 'unsafe-inline' https:; connect-src 'self' https:; frame-src https:; img-src 'self' data: blob: https:; style-src 'self' 'unsafe-inline' https://accounts.google.com; font-src 'self' data: https:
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


def build_dist(mods):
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
    write_hidden(hidden)
    split_catalog(mods)
    stamp_index()
    build_dist(mods)
