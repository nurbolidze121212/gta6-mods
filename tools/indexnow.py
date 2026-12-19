"""Сообщает поисковикам (Bing, Yandex, Seznam, Naver через IndexNow) обо всех страницах сайта.
Берёт живой sitemap.xml, раз в сутки (data/indexnow-state.json). Ключ — файл root/<ключ>.txt (лежит в корне сайта).
Запуск: python tools/indexnow.py [--force]"""
import glob, json, os, re, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.environ.get("SITE_URL", "https://gta6-mods.pages.dev").rstrip("/")
STATE = os.path.join(ROOT, "data", "indexnow-state.json")


def main():
    keys = [os.path.basename(p)[:-4] for p in glob.glob(os.path.join(ROOT, "root", "*.txt"))
            if re.fullmatch(r"[0-9a-f]{32}", os.path.basename(p)[:-4])]
    if not keys:
        return print("IndexNow: нет ключа в root/")
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    if "--force" not in sys.argv and time.time() - state.get("last", 0) < 20 * 3600:
        return print("IndexNow: уже отправляли сегодня")
    try:
        xml = urllib.request.urlopen(urllib.request.Request(SITE + "/sitemap.xml", headers={"User-Agent": "Mozilla/5.0 (vice-mods indexnow)"}), timeout=30).read().decode("utf-8")
    except Exception as e:
        return print("IndexNow: sitemap недоступен:", e)
    urls = sorted(set(re.findall(r"<loc>([^<]+)</loc>", xml)))[:10000]
    body = json.dumps({"host": SITE.split("//")[1], "key": keys[0],
                       "keyLocation": f"{SITE}/{keys[0]}.txt", "urlList": urls}).encode()
    req = urllib.request.Request("https://www.bing.com/indexnow", data=body,
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        code = urllib.request.urlopen(req, timeout=60).status
    except urllib.error.HTTPError as e:
        code = e.code
    except Exception as e:
        return print("IndexNow: ошибка", e)
    print(f"IndexNow: {len(urls)} адресов, ответ {code}")
    if code in (200, 202):
        json.dump({"last": time.time(), "count": len(urls)}, open(STATE, "w"))


if __name__ == "__main__":
    main()
