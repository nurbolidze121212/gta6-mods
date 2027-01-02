"""Проверяет антивирусом ClamAV файлы, которые отдаёт кнопка «Скачать» на живом сайте.

Запускается на GitHub (.github/workflows/scan.yml), нужен clamscan:  python tools/scan_files.py [минут]
Результат — data/scan-state.json: {адрес: {s: ok|bad|part, d: дата, e: ETag, h: sha256, t: угроза}}; на странице мода его показывает build_site.py.
Файл проверяется один раз; снова — если он изменился или прошло 30 дней (базы антивируса пополняются).
"""
import collections
import datetime
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "data", "scan-state.json")
SITE = (os.environ.get("SITE_URL") or "https://gta6-mods.pages.dev").rstrip("/") + "/"
MAX = 2_000_000_000  # shortcut: ClamAV не открывает файлы больше 2 ГБ; появятся такие моды — нужен другой антивирус
EICAR = "".join(reversed(["$H+H*", "ANTIVIRUS-TEST-FILE!", "$EICAR-STANDARD-", "X5O!P%@AP[4\\PZX54(P^)7CC)7}"]))  # безвредная проверочная строка


def ask(url, first_byte=False):
    h = {"User-Agent": "Mozilla/5.0"}
    if first_byte:
        h["Range"] = "bytes=0-0"
    return urllib.request.urlopen(urllib.request.Request(urllib.parse.quote(url, safe=":/?&=%#+@!$,;~()*'"), headers=h), timeout=60)


def live_files():
    """{адрес: имя мода} — популярные первыми. Ключ как в каталоге: путь files/… или ссылка на релиз."""
    def js(path, head):
        return json.JSONDecoder().raw_decode(ask("%s%s?scan=%d" % (SITE, path, time.time())).read().decode("utf-8").split(head, 1)[1].lstrip())[0]
    local = js("js/local-files.js", "window.LOCAL_FILES =")
    out = {}
    for m in sorted(js("js/catalog.js", "window.CATALOG="), key=lambda m: -(m.get("downloads") or 0)):
        url = (local.get(m["id"]) or [(m.get("gh") or {}).get("main")])[0]
        if url:
            out.setdefault(url, m["name"])
    return out


def full(url):
    return url if url.startswith("http") else SITE + url


def probe(url):
    """(размер, ETag) без скачивания; None — сервер не ответил, попробуем в следующий запуск."""
    try:
        with ask(full(url), True) as r:
            size = (r.headers.get("Content-Range") or "").rsplit("/", 1)[-1]
            return int(size) if size.isdigit() else None, r.headers.get("ETag") or ""
    except Exception as e:
        print("  нет ответа:", url, e)


def due(rec, etag, today):
    return not rec or rec["e"] != etag or (today - datetime.date.fromisoformat(rec["d"])).days >= 30


def parse(text):
    """Вывод clamscan -> {имя файла: (ok|bad|part, угроза)}. Превышен предел распаковки — «part», а не «чисто»."""
    out = {}
    for line in text.splitlines():
        path, _, res = line.rpartition(": ")
        name = os.path.basename(path)
        if res == "OK":
            out[name] = ("ok", "")
        elif res.endswith(" FOUND"):
            t = res[:-6]
            out[name] = ("part", "") if t.startswith("Heuristics.Limits.Exceeded") or "Encrypted" in t else ("bad", t)
    return out


def clam(folder):
    r = subprocess.run(["clamscan", "--no-summary", "--stdout", "--recursive", "--max-filesize=2000M", "--max-scansize=4000M", "--max-files=200000",
                        "--max-scantime=900000", "--alert-exceeds-max=yes", "--alert-encrypted-archive=yes", folder], capture_output=True, text=True, errors="replace")
    if r.returncode > 1:
        print("  clamscan:", (r.stderr or r.stdout)[-500:])
    return parse(r.stdout)


def fetch(url, path):
    h, n = hashlib.sha256(), 0
    with ask(full(url)) as r, open(path, "wb") as f:
        while chunk := r.read(1 << 20):
            n += len(chunk)
            if n > MAX:
                raise ValueError("больше 2 ГБ")
            h.update(chunk)
            f.write(chunk)
    return h.hexdigest()


def main(minutes):
    end, today = time.time() + minutes * 60, datetime.date.today()
    with tempfile.TemporaryDirectory() as d:  # антивирус обязан найти проверочную строку, иначе его «чисто» ничего не значит
        open(os.path.join(d, "eicar"), "w").write(EICAR)
        if clam(d).get("eicar", ("",))[0] != "bad":
            sys.exit("ClamAV не нашёл проверочный файл EICAR — результатам нельзя верить")
    files = live_files()
    state = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {}
    state = {u: r for u, r in state.items() if u in files}
    with ThreadPoolExecutor(16) as ex:
        info = dict(zip(files, ex.map(probe, files)))
    todo = collections.deque()
    for u, i in info.items():
        if i and due(state.get(u), i[1], today):
            if u in state and state[u]["e"] != i[1]:
                del state[u]  # файл подменили: старая отметка к нему не относится
            todo.append((u, i[0] or 50_000_000, i[1]))
    print("Файлов %d, проверить %d" % (len(files), len(todo)), flush=True)
    lock = threading.Lock()

    def work(_):
        while time.time() < end:
            batch, total = [], 0
            with lock:
                while todo and len(batch) < 40 and (not batch or total + todo[0][1] < 600_000_000):
                    batch.append(todo.popleft())
                    total += batch[-1][1]
            if not batch:
                return
            with tempfile.TemporaryDirectory() as d:
                got = {}
                for n, (u, _, etag) in enumerate(batch):
                    try:
                        got[str(n)] = (u, etag, fetch(u, os.path.join(d, str(n))))
                    except Exception as e:
                        print("  не скачался:", u, e, flush=True)
                        if os.path.exists(os.path.join(d, str(n))):
                            os.remove(os.path.join(d, str(n)))
                res = clam(d)
            with lock:
                for n, (u, etag, sha) in got.items():
                    if n in res:
                        s, t = res[n]
                        state[u] = {"s": s, "d": today.isoformat(), "e": etag, "h": sha, **({"t": t} if t else {})}
                        if s != "ok":
                            print("  %s %s | %s | %s" % (s.upper(), files[u][:60], t, u), flush=True)
                print("  осталось %d" % len(todo), flush=True)

    try:
        with ThreadPoolExecutor(4) as ex:
            list(ex.map(work, range(4)))
    finally:
        json.dump(state, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=0, sort_keys=True)
        print("Итог:", dict(collections.Counter(r["s"] for r in state.values())), "не проверено:", len(files) - len(state))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 120)
