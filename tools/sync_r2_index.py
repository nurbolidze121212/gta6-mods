"""Подтягивает список файлов модов, лежащих в Cloudflare R2, и пишет js/local-files.js с прямыми ссылками.

Запуск: python tools/sync_r2_index.py   (автосборка вызывает сама)
Адрес R2: переменная окружения R2_PUBLIC_URL или publish.json -> r2_public_url.
Список ведёт tools/import-downloads.ps1: при импорте файл и обновлённый index.json кладутся в R2.
Файлы из локальной папки files/ тоже остаются в списке (для запуска с компьютера).
"""
import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "js", "local-files.js")
sys.stdout.reconfigure(encoding="utf-8")


def r2_base():
    url = os.environ.get("R2_PUBLIC_URL", "")
    if not url and os.path.exists(os.path.join(ROOT, "publish.json")):
        url = json.load(open(os.path.join(ROOT, "publish.json"), encoding="utf-8")).get("r2_public_url", "")
    return url.rstrip("/")


def main():
    files = {}
    local_dir = os.path.join(ROOT, "files")
    if os.path.isdir(local_dir):
        for mid in os.listdir(local_dir):
            d = os.path.join(local_dir, mid)
            if os.path.isdir(d):
                names = [f for f in os.listdir(d) if os.path.isfile(os.path.join(d, f))]
                if names:
                    files[mid] = ["files/%s/%s" % (mid, n) for n in names]
    base = r2_base()
    n_r2 = 0
    if base:
        try:
            req = urllib.request.Request(base + "/index.json", headers={"User-Agent": "vice-mods-build", "Cache-Control": "no-cache"})
            index = json.load(urllib.request.urlopen(req, timeout=30))
            for mid, names in index.items():
                urls = [base + "/" + urllib.request.quote("%s/%s" % (mid, n)) for n in names]
                have = {p.rsplit("/", 1)[1] for p in files.get(mid, [])}
                files[mid] = files.get(mid, []) + [u for u in urls if urllib.request.unquote(u.rsplit("/", 1)[1]) not in have]
                n_r2 += len(names)
        except Exception as e:
            print("R2 index.json не прочитан:", e)
    # большие файлы модов, загруженных на сайт, лежат в R2 по своим адресам (tools/sync_uploads.py)
    up = os.path.join(ROOT, "data", "uploads-files.json")
    if os.path.exists(up):
        for mid, urls in json.load(open(up, encoding="utf-8")).items():
            files.setdefault(mid, []).extend(u for u in urls if u not in files.get(mid, []))
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("// Генерируется tools/sync_r2_index.py. Не редактируй руками.\nwindow.LOCAL_FILES = ")
        json.dump(files, f, ensure_ascii=False)
        f.write(";\n")
    print("Файлы модов: %d модов, из R2: %d файлов" % (len(files), n_r2))


if __name__ == "__main__":
    main()
