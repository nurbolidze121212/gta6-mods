"""Собирает ВЕСЬ каталог модов GTA VI с libertycity.net и vgtimes.com.

Запуск:   python tools/update_catalog.py            (полный обход, уже скачанные фото не качаются заново)
          python tools/update_catalog.py --quick    (только первые страницы списков — свежие моды)

Что делает:
  1. Обходит страницы списков файлов GTA 6 на обоих сайтах.
  2. Для каждого мода открывает его страницу: фото, описание (русское с libertycity.ru, если есть),
     версии файлов, размер, дата, скачивания, рейтинг, проверка VirusTotal.
  3. Сохраняет фото в img/mods/<id>/ и данные в data/catalog-full.json (сайт собирает tools/build_site.py).
Моды 18+ пропускаются. Сами архивы модов НЕ качаются: источники отдают их по одноразовому токену.
Свой файл для кнопки «Скачать» кладётся в files/<id>/ (см. tools/import-downloads.ps1).
"""
import html
import json
import os
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
MAX_IMAGES = 5
QUICK = "--quick" in sys.argv
sys.stdout.reconfigure(encoding="utf-8")

ADULT = re.compile(r"18\+|adult|nsfw|nude|naked|sex|hentai|boobs|ostim|sexlab|грудь|раздева|обнаж|голая|голые", re.I)
# откровенно, но допустимо: показываем с размытой обложкой и вопросом «Тебе есть 18?»
ADULT_SOFT = re.compile(r"intimate|escort|body shape|morph|relove|stripper|strip ?club|breast|lingerie|bikini|body ?kit|weight gain|thicc|seduc|romance|интим|эскорт|стриптиз", re.I)


def get(url, binary=False, tries=3):
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ru,en;q=0.8"})
            with urllib.request.urlopen(req, timeout=40) as r:
                data = r.read()
                return data if binary else data.decode("utf-8", "ignore")
        except Exception:
            if n == tries - 1:
                raise
            time.sleep(2 + n * 3)


def text(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


# ---------------------------------------------------------------- описание
class Clean(HTMLParser):
    KEEP = {"p", "b", "strong", "i", "em", "ul", "ol", "li", "br", "h2", "h3", "h4", "code", "a", "blockquote"}
    DROP = {"script", "style", "ins", "iframe", "noscript", "svg", "form", "button", "select"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip, self.divs = [], 0, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "div":
            cls = a.get("class", "") or ""
            bad = any(k in cls for k in ("banner", "thisad", "adslot", "media_gallery", "a_video", "a_media", "slideGallery"))
            self.divs.append(bad)
            self.skip += bad
            return
        if tag in self.DROP:
            self.skip += 1
            return
        if self.skip or tag not in self.KEEP:
            return
        if tag == "a":
            href = a.get("href") or ""
            if href.startswith("http") and not re.search(r"libertycity|vgtimes|vgtim\.es", href):
                self.out.append('<a href="%s" target="_blank" rel="noopener noreferrer">' % html.escape(href, True))
            else:
                self.out.append("<a>")
        elif tag == "br":
            self.out.append("<br>")
        else:
            self.out.append("<%s>" % tag)

    def handle_endtag(self, tag):
        if tag == "div":
            if self.divs and self.divs.pop():
                self.skip -= 1
            return
        if tag in self.DROP:
            self.skip = max(0, self.skip - 1)
            return
        if not self.skip and tag in self.KEEP and tag != "br":
            self.out.append("</%s>" % tag)

    def handle_data(self, d):
        if not self.skip:
            self.out.append(html.escape(d, False))


def clean_html(fragment):
    c = Clean()
    c.feed(fragment)
    s = "".join(c.out)
    s = re.sub(r"<a>(.*?)</a>", r"\1", s, flags=re.S)
    s = re.sub(r"<(p|li|b|strong|i|em)>\s*</\1>", "", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()[:20000]


def balanced_div(page, start):
    depth = 0
    for m in re.finditer(r"<(/?)div\b[^>]*>", page[start:]):
        depth += -1 if m.group(1) else 1
        if depth == 0:
            return page[start:start + m.end()]
    return page[start:start + 30000]


def extract_description(page):
    m = re.search(r'<div[^>]*class="description_text"', page) or re.search(r'<div class="file_story"', page)
    if m:
        return clean_html(balanced_div(page, m.start()))
    m = re.search(r'<div class="file_down_desc">', page)
    if not m:
        return ""
    block = balanced_div(page, m.start())
    tail = block.split("download_page_content", 1)
    block = re.split(r'<div class="file_top_block"', block)[0] + (tail[1] if len(tail) > 1 else "")
    block = re.sub(r'<ul class="download_files_list".*?</ul>', "", block, flags=re.S)
    block = re.sub(r'<div class="tg_bigdl_data".*?</div>', "", block, flags=re.S)
    return clean_html(block)


# ---------------------------------------------------------------- страница мода
def parse(page):
    d = {}
    g = re.search(r'<ul class="slideGallery".*?</ul>', page, re.S)
    d["images"] = list(dict.fromkeys(re.findall(r'data-src="(https://[^"]+\.(?:webp|jpe?g|png))"', g.group(0)))) if g else []
    t = re.search(r'<h1 class="title"[^>]*>(.*?)</h1>', page, re.S)
    d["title"] = text(t.group(1)) if t else ""
    m = re.search(r'<div class="gp2 cat">(.*?)</div>', page, re.S)
    d["cat"] = text(m.group(1)) if m else ""
    m = re.search(r'<div class="gp1">\s*(?:Size|Размер):\s*</div>\s*<div class="gp2">(.*?)</div>', page, re.S)
    d["size"] = text(m.group(1)).replace("Мб", "MB").replace("Кб", "KB").replace("Гб", "GB") if m else ""
    m = re.search(r'"datePublished":\s*"([\d-]+)"', page) or re.search(r'<time datetime="([\d-]+)"', page)
    d["date"] = m.group(1) if m else ""
    m = re.search(r"UserDownloads:(\d+)", page) or re.search(r'<div class="gp1">(?:Downloads|Скачиваний):</div>\s*<div class="gp3">\s*([\d\s]+)', page)
    d["downloads"] = int(re.sub(r"\D", "", m.group(1)) or 0) if m else 0
    m = re.search(r'data-votes="(\d+)" data-plus="(\d+)" data-minus="(\d+)" data-current="([\d.]+)"', page)
    d["votes"], d["likes"], d["rating"] = (int(m.group(1)), int(m.group(2)), float(m.group(4))) if m else (0, 0, 0.0)
    m = re.search(r'class="comm_num">(\d+)<', page)
    d["comments"] = int(m.group(1)) if m else 0
    m = re.search(r'<div class="gp1">\s*(?:Author|Автор):\s*</div>\s*<div class="gp2[^"]*">(.*?)</div>\s*</div>', page, re.S)
    d["author"] = re.sub(r"\s*(Подробнее|More details)$", "", text(re.sub(r'<a href="#" class="l_ks show_more".*', "", m.group(1), flags=re.S))) if m else ""
    if not d["author"]:
        m = re.search(r'"author":\s*\{\s*"@type":\s*"Person",\s*"name":\s*"([^"]+)"', page)
        d["author"] = html.unescape(m.group(1)) if m else ""
    m = re.search(r"(?:Author's contacts|Контакты автора):</div>\s*<div class=\"gp2\"><a class=\"l_ks\" href=\"([^\"]+)\"", page)
    d["authorSite"] = m.group(1) if m else ""
    files = []
    for li in re.findall(r'<li class="internal">(.*?)</li>', page, re.S):
        f = {}
        for k, rx in (("date", r'class="fdate">(.*?)</div>'), ("note", r'class="filenote">(.*?)</div>'), ("name", r'class="filename">(.*?)</span>')):
            mm = re.search(rx, li, re.S)
            f[k] = text(mm.group(1)) if mm else ""
        mm = re.search(r'title="(?:Download|Скачать) \(([^)]+)\)"', li)
        f["size"] = mm.group(1) if mm else ""
        mm = re.search(r'class="virustotal (\w+)"', li)
        f["vt"] = mm.group(1) if mm else ""
        mm = re.search(r'href="(https://www\.virustotal\.com/[^"]+)"', li)
        f["vtUrl"] = mm.group(1) if mm else ""
        if f["name"]:
            files.append(f)
    d["files"] = files
    d["description"] = extract_description(page)
    return d


# ---------------------------------------------------------------- списки
def list_items(base, pages_rx, page_url, link_rx, host):
    first = get(base)
    pages = [int(p) for p in re.findall(pages_rx, first)]
    last = 1 if QUICK else max(pages or [1])
    out = []
    for n in range(1, last + 1):
        h = first if n == 1 else get(page_url % n)
        for u in re.findall(link_rx, h):
            u = u if u.startswith("http") else host + u
            if u not in out:
                out.append(u)
        print("  список %s: страница %d/%d, всего %d" % (base.split("/")[2], n, last, len(out)), flush=True)
        time.sleep(0.6)
    return out


SKIP_CAT = re.compile(r"wallpaper|обои|video|trailer|видео|18\+|adult", re.I)

NAME_RULES = [
    ("saves", r"\bsave|savegame|сохранен|% game completion|\d+% "),
    ("loader", r"script hook|scripthook|mod loader|asi loader|загрузчик"),
    ("trainer", r"mod menu|trainer|трейнер|мод-меню|menyoo|\bmenu\b"),
    ("vehicles", r"\bcars?\b|vehicle|garage|headlight|tuning|машин|автосалон|\bauto"),
    ("characters", r"outfit|wardrobe|hair|makeup|character|protagonist|\bpeds?\b|skin|clothing|одежд|персонаж|макияж"),
    ("weapons", r"weapon|\bguns?\b|оружи"),
    ("sound", r"radio|music|spotify|sound|audio|радио|музык|звук"),
    ("maps", r"\bmap\b|gps|карта"),
    ("graphics", r"graphic|frame gen|\bfps\b|reshade|enb|lighting|графи"),
]
CAT_RULES = [
    ("saves", r"save|сохран"),
    ("trainer", r"trainer|mod menu|cheat mod|трейнер|мод-меню"),
    ("loader", r"script writing"),
    ("tools", r"program|editor|tool|table|parameter|программ|редактор"),
    ("vehicles", r"car|vehicle|transport|машин|транспорт"),
    ("characters", r"skin|character|player|cloth|скин|персонаж|одежд"),
    ("weapons", r"weapon|оружи"),
    ("graphics", r"graphic|reshade|enb|texture|графи"),
    ("maps", r"map|карт"),
    ("sound", r"sound|radio|music|звук|радио"),
    ("gameplay", r"gameplay|геймплей"),
    ("scripts", r"script|скрипт"),
]


def category(cat, name):
    n, c = name.lower(), cat.lower()
    generic = re.search(r"script|various|gameplay|cheat mod|скрипт|разн", c)
    if generic or not c:
        for cid, rx in NAME_RULES:
            if re.search(rx, n):
                return cid
    for cid, rx in CAT_RULES:
        if re.search(rx, c):
            return cid
    for cid, rx in NAME_RULES:
        if re.search(rx, n):
            return cid
    return "misc"


def mod_id(url):
    m = re.search(r"/(\d+)-([a-z0-9-]+)\.html", url)
    site = "lc" if "libertycity" in url else "vg"
    return "%s%s-%s" % (site, m.group(1), "-".join(m.group(2).split("-")[:5]))


def norm(s):
    return re.sub(r"[^a-z0-9а-я]", "", re.split(r"[—–(\[|]", s.lower())[0])


def ru_url(url):
    m = re.match(r"https://libertycity\.net/files/(?:([a-z0-9-]+)/)?(\d+)-", url)
    return "https://libertycity.ru/files/%s/%s-.html" % (m.group(1) or "gta-6", m.group(2)) if m else None


def fetch_mod(url, old):
    item = {}
    mid = mod_id(url)
    prev = old.get(mid)
    page = get(url)
    d = parse(page)
    m = re.search(r'<meta name="description" content="([^"]*)"', page)
    item["description"] = m.group(1) if m else ""
    if SKIP_CAT.search(d["cat"]) or ADULT.search(d["title"] + " " + d["cat"]) or (d["cat"] and not d["cat"].upper().startswith("GTA 6")):
        return None
    if prev and prev.get("ru") and prev.get("descriptionRu"):
        d["ru"], d["descriptionRu"], d["filesRu"] = prev["ru"], prev["descriptionRu"], prev.get("filesRu", [])
    elif "libertycity" in url:
        try:
            r = parse(get(ru_url(url)))
            if r["description"]:
                d["ru"], d["descriptionRu"], d["filesRu"] = r["title"], r["description"], r["files"]
        except Exception:
            pass
    folder = os.path.join(ROOT, "img", "mods", mid)
    os.makedirs(folder, exist_ok=True)
    local = []
    imgs = d.pop("images")
    # 18+ на libertycity: без входа с подтверждённым возрастом отдаются только размытые заглушки 100x56 — их не берём
    d["adult"] = 'adult_blocked' in page or bool(ADULT_SOFT.search(d["title"] + " " + item.get("description", "")))
    if 'adult_blocked' in page:
        imgs = []
    for i, src in enumerate(imgs[:MAX_IMAGES], 1):
        ext = os.path.splitext(src.split("?")[0])[1] or ".webp"
        path = os.path.join(folder, "%d%s" % (i, ext))
        try:
            # у мода была метка 18+ — на диске могла остаться размытая заглушка, берём фото заново
            if (prev or {}).get("adult") or not os.path.exists(path) or os.path.getsize(path) == 0:
                open(path, "wb").write(get(src, True))
                if os.path.exists(path + ".opt"):
                    os.remove(path + ".opt")
            local.append("img/mods/%s/%d%s" % (mid, i, ext))
        except Exception:
            pass
    d.update({
        "id": mid, "url": url, "site": "libertycity" if "libertycity" in url else "vgtimes",
        "images": local, "name": d["title"],
        "category": category(d["cat"], d["title"]),
        "short": text(item.get("description", ""))[:220],
    })
    return d


def main():
    out_js = os.path.join(ROOT, "data", "catalog-full.json")
    os.makedirs(os.path.dirname(out_js), exist_ok=True)
    old = {}
    if os.path.exists(out_js):
        try:
            old = {m["id"]: m for m in json.load(open(out_js, encoding="utf-8"))}
        except Exception:
            old = {}
    print("Списки…")
    urls = list_items("https://libertycity.net/files/gta-6/", r"/files/gta-6/page(\d+)/", "https://libertycity.net/files/gta-6/page%d/",
                      r'href="((?:https://libertycity\.net)?/files/(?:gta-6/)?\d+-[a-z0-9-]+\.html)"', "https://libertycity.net")
    urls += list_items("https://vgtimes.com/games/gta-6/files/", r"/games/gta-6/files/page/(\d+)/", "https://vgtimes.com/games/gta-6/files/page/%d/",
                       r'href="((?:https://vgtimes\.com)?/games/gta-6/files/(?:[a-z0-9-]+/)*\d+-[a-z0-9-]+\.html)"', "https://vgtimes.com")
    # метку 18+ источник часто снимает позже: такие моды перечитываем каждый запуск, иначе она остаётся навсегда
    # (страницу, которую источник переименовал, — нет: у неё уже есть запись с тем же номером и новым адресом)
    seen = {mod_id(u) for u in urls}
    nums = [i.split("-")[0] for i in seen | set(old)]
    urls += [m["url"] for m in old.values() if m.get("adult") and m.get("site") == "libertycity"
             and m["id"] not in seen and nums.count(m["id"].split("-")[0]) == 1]
    todo = [u for u in urls if not ADULT.search(u)]
    print("Ссылок к обработке: %d" % len(todo))

    result, done = dict(old) if QUICK else {}, [0]

    names = {}

    def work(it):
        try:
            d = fetch_mod(it, old)
            if not d:
                return
            key = norm(d["name"])
            if key in names and names[key] != d["id"]:
                if d["site"] == "vgtimes":
                    return
                result.pop(names[key], None)
            names[key] = d["id"]
            result[d["id"]] = d
            done[0] += 1
            print("  ✓ %3d  %-60s %d фото  %s" % (done[0], d["name"][:60], len(d["images"]), d["category"]), flush=True)
        except Exception as e:
            print("  ✗ %s: %s" % (it[-70:], e), flush=True)
        time.sleep(0.4)

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(work, todo))

    best = {}
    for m in result.values():
        if m.get("site") not in ("libertycity", "vgtimes"):
            continue  # моды других источников добавляются ниже как есть (без дублей)
        if m.get("cat") and (not m["cat"].upper().startswith("GTA 6") or SKIP_CAT.search(m["cat"])):
            continue
        k = norm(m["name"])
        o = best.get(k)
        if not o or (o["site"] != "libertycity" and m["site"] == "libertycity") or (o["site"] == m["site"] and m["downloads"] > o["downloads"]):
            best[k] = m
    mods = sorted(best.values(), key=lambda m: m.get("date", ""), reverse=True)
    # моды других источников (allgta6mods и т.д.) обновляются своими скриптами — сохраняем их
    mods += [m for m in old.values() if m.get("site") not in ("libertycity", "vgtimes")]
    for m in mods:
        o = old.get(m["id"])
        if not o:
            continue
        # служебные метки других скриптов: прямой файл GitHub, когда искали/проверяли (чтобы не долбить сайты заново)
        for k in ("gh", "ghSearched", "ghChecked"):
            if o.get(k) and not m.get(k):
                m[k] = o[k]
        if "github.com/" in (o.get("authorSite") or "") and "github.com/" not in (m.get("authorSite") or ""):
            m["authorSite"] = o["authorSite"]
    with open(out_js, "w", encoding="utf-8") as f:
        json.dump(mods, f, ensure_ascii=False)
    print("Готово: %d модов -> %s" % (len(mods), out_js))


if __name__ == "__main__":
    main()
