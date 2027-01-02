"""Настоящие скриншоты вместо серой карточки репозитория GitHub.

Запуск:  python tools/readme_images.py   (автосборка; каждый мод проверяется один раз — метка readmeChecked)
Для модов без своих фото (или только с превью репозитория og.webp) берёт до 4 картинок из README на GitHub:
скриншоты PNG/JPG/WebP/GIF (GIF -> первый кадр), без значков, аватаров и логотипов меньше 400 px.
Если в README картинок нет — остаётся превью репозитория (build_site.py).
"""
import io
import json
import os
import re
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FULL = os.path.join(ROOT, "data", "catalog-full.json")
sys.stdout.reconfigure(encoding="utf-8")
HDR = {"User-Agent": "vice-mods-catalog", "Accept": "application/vnd.github.html"}
if os.environ.get("GITHUB_TOKEN"):
    HDR["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
SKIP = re.compile(r"shields\.io|badge|\.svg(\?|$)|gravatar|avatars\.githubusercontent|star-history|ko-fi|buymeacoffee|paypal|discord|logo|icon", re.I)


def repo_of(m):
    if (m.get("gh") or {}).get("page"):
        return ""  # репозиторий не на GitHub
    for u in [(m.get("gh") or {}).get("repo", ""), m.get("authorSite") or "", m.get("repo") or ""]:
        r = re.search(r"(?:github\.com/)?([\w.-]+/[\w.-]+)$", u.rstrip("/")) if u else None
        if r and "/" in r.group(1):
            return r.group(1).removesuffix(".git")
    return ""


def readme_html(repo):
    """Картинки README. Сначала raw.githubusercontent.com (без лимита API), относительные пути -> абсолютные."""
    for name in ("README.md", "readme.md", "Readme.md", "README.MD"):
        try:
            req = urllib.request.Request("https://raw.githubusercontent.com/%s/HEAD/%s" % (repo, name), headers={"User-Agent": "vice-mods-catalog"})
            md = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
        except Exception:
            continue
        base = "https://raw.githubusercontent.com/%s/HEAD/" % repo
        urls = re.findall(r'!\[[^\]]*\]\(\s*<?([^)\s>]+)', md) + re.findall(r'<img[^>]+src=["\']([^"\']+)', md)
        out = []
        for u in urls:
            if u.startswith("//"):
                u = "https:" + u
            elif not u.startswith("http"):
                u = base + u.lstrip("./")
            u = re.sub(r"https://github\.com/([^/]+/[^/]+)/blob/", r"https://raw.githubusercontent.com/\1/", u)
            out.append(u)
        return "".join('<img src="%s">' % u for u in out)
    return ""


def main():
    from PIL import Image
    mods = json.load(open(FULL, encoding="utf-8"))
    def is_card(rel):
        """Превью репозитория GitHub: og.webp или картинка ровно 1200x600 (так её сохраняет source_allgta6mods.py)."""
        if os.path.basename(rel).startswith("og"):
            return True
        try:
            with Image.open(os.path.join(ROOT, rel)) as im:
                return im.size == (1200, 600)
        except Exception:
            return True
    todo = [m for m in mods if not m.get("readmeChecked") and repo_of(m) and all(is_card(x) for x in m.get("images", []))]
    print("Скриншоты из README: проверяю %d модов" % len(todo))
    got = 0
    for m in todo:
        repo = repo_of(m)
        try:
            html = readme_html(repo)
        except RuntimeError as e:
            print("  ! %s — продолжу в следующий раз" % e)
            break
        m["readmeChecked"] = 1
        srcs = []
        for src in re.findall(r'<img[^>]+src="([^"]+)"', html):
            src = src.replace("&amp;", "&")
            if src.startswith("/"):
                src = "https://github.com" + src
            if src.startswith("https://") and not SKIP.search(src) and src not in srcs:
                srcs.append(src)
        folder = os.path.join(ROOT, "img", "mods", m["id"])
        images = []
        for src in srcs[:8]:
            if len(images) >= 4:
                break
            try:
                data = urllib.request.urlopen(urllib.request.Request(src, headers={"User-Agent": "vice-mods-catalog"}), timeout=30).read()
                if len(data) < 8000 or len(data) > 15e6:
                    continue
                with Image.open(io.BytesIO(data)) as im:
                    if im.width < 400 or im.height < 220 or im.width / im.height > 4:
                        continue  # значки, логотипы, полоски
                    os.makedirs(folder, exist_ok=True)
                    name = "r%d.webp" % (len(images) + 1)
                    im.convert("RGB").save(os.path.join(folder, name), "WEBP", quality=84)
                images.append("img/mods/%s/%s" % (m["id"], name))
            except Exception:
                pass
        if images:
            m["images"] = images
            got += 1
            print("  ✓ %-45s %d фото" % (m["name"][:45], len(images)))
        time.sleep(0.8 if os.environ.get("GITHUB_TOKEN") else 1.5)
    json.dump(mods, open(FULL, "w", encoding="utf-8"), ensure_ascii=False)
    print("Скриншоты из README: найдены у %d модов" % got)


if __name__ == "__main__":
    main()
