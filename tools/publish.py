"""Публикация на Cloudflare: сайт -> Pages, большие файлы модов (>25 МБ) -> R2.

Запуск: python tools/publish.py           (вызывает ОПУБЛИКОВАТЬ.cmd)
        python tools/publish.py --dry     (только собрать dist/, ничего не выкладывать)
Настройки: publish.json (создаётся при первом запуске).
"""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
CFG = os.path.join(ROOT, "publish.json")
LIMIT = 25 * 1024 * 1024
DRY = "--dry" in sys.argv
sys.stdout.reconfigure(encoding="utf-8")

DEFAULT = {
    "pages_project": "gta6-mods",
    "r2_bucket": "vice-mods-files",
    "r2_public_url": "",
    "_help": "r2_public_url: публичный адрес бакета R2 (Cloudflare -> R2 -> бакет -> Settings -> Public access, "
             "r2.dev или свой поддомен, например https://files.твой-домен). Нужен только для файлов больше 25 МБ."
}


def run(args):
    print("  >", " ".join(args), flush=True)
    return subprocess.run(args, cwd=ROOT, shell=(os.name == "nt")).returncode


def main():
    if not os.path.exists(CFG):
        json.dump(DEFAULT, open(CFG, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    cfg = json.load(open(CFG, encoding="utf-8"))

    if run([sys.executable, os.path.join("tools", "build_site.py")]) != 0:
        sys.exit("Сборка не удалась")

    # Большие файлы: убрать из dist (Pages их не примет), выложить в R2, ссылки на сайте указать на R2.
    lf = os.path.join(DIST, "js", "local-files.js")
    raw = open(lf, encoding="utf-8").read()
    local = json.loads(raw.split("=", 1)[1].strip().rstrip(";") or "{}")
    big, dropped = [], []
    base = cfg.get("r2_public_url", "").rstrip("/")
    for mid, paths in list(local.items()):
        keep = []
        for p in paths:
            full = os.path.join(DIST, *p.split("/"))
            if os.path.exists(full) and os.path.getsize(full) > LIMIT:
                os.remove(full)
                if base:
                    big.append((p, os.path.join(ROOT, *p.split("/"))))
                    keep.append(base + "/" + p[len("files/"):])
                else:
                    dropped.append(p)
            else:
                keep.append(p)
        if keep:
            local[mid] = keep
        else:
            del local[mid]
    with open(lf, "w", encoding="utf-8") as f:
        f.write("window.LOCAL_FILES=" + json.dumps(local, ensure_ascii=False, separators=(",", ":")) + ";\n")
    # новая версия local-files.js в dist/index.html, чтобы CDN не отдал старую
    idx = os.path.join(DIST, "index.html")
    s = open(idx, encoding="utf-8").read()
    s = re.sub(r'js/local-files\.js\?v=\w+', "js/local-files.js?v=%x" % (abs(hash(json.dumps(local))) & 0xffffffff), s)
    open(idx, "w", encoding="utf-8").write(s)

    n_local = sum(len(v) for v in local.values())
    print("Файлов модов на сайте: %d (из них в R2: %d)" % (n_local, len(big)))
    if dropped:
        print("! Больше 25 МБ и не задан r2_public_url в publish.json — эти моды пока скрыты:")
        for p in dropped:
            print("   ", p)
    if DRY:
        print("Пробный режим: ничего не выложено. Папка:", DIST)
        return

    for p, src in big:
        key = cfg["r2_bucket"] + "/" + p[len("files/"):]
        if run(["npx", "--yes", "wrangler@latest", "r2", "object", "put", key, "--file", src, "--remote"]) != 0:
            sys.exit("Не удалось выложить в R2: " + p)
    if run(["npx", "--yes", "wrangler@latest", "pages", "deploy", "dist", "--project-name", cfg["pages_project"],
            "--branch", "main", "--commit-dirty=true"]) != 0:
        sys.exit("Публикация на Pages не удалась")
    print("Готово: https://%s.pages.dev" % cfg["pages_project"])


if __name__ == "__main__":
    main()
