"""Самопроверка выбора файлов и дублей, без сети:  python tools/test_tools.py"""
import datetime
import io
import os
import sys
import urllib.error
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_site as b  # noqa: E402
import find_on_gtahub as h  # noqa: E402
import github_releases as g  # noqa: E402
import source_gta6repo as r6  # noqa: E402


def mod(mid, name, author, site=""):
    return {"id": mid, "name": name, "author": author, "authorSite": site}


def archive(*names):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n in names:
            z.writestr(n, "x")
    return buf.getvalue()


# чужой репозиторий из описания (загрузчик) не считается файлом мода
assert not g.is_own(mod("lc250812-tornado-mod", "Tornado Mod", "TheDonBro"), "0x000NULL/vicehook")
assert not g.is_own(mod("lc251049-trucker-company", "Trucker Company for VISE", "Lucas Fagotti"), "letilav0/VISE")
assert not g.is_own(mod("lc249921-leonida-menu", "Leonida Menu", "gr33k"), "gr33k/Leonida-MP3-Builder")
assert g.is_own(mod("lc249494-vise", "VISE", "letilav0"), "letilav0/VISE")
assert g.is_own(mod("lc250016-mobile-mechanic", "Mobile Mechanic", "OfficerDoofy"), "LaunchLaneConversions/mobile-mechanic-toronto")
assert g.is_own(mod("x1-abc", "Abc", "Someone", "https://github.com/a/zzz"), "a/zzz")

# готовая сборка важнее архива исходников
assert g.score("VICEHUSTLING-1.7.1.zip") > g.score("VICEHUSTLING-1.7.1-source.zip")
assert g.score("Resource-Pack.zip") == g.score("Pack.zip")

assert g.pick("a/b", "v1", [{"name": n, "url": n, "date": ""} for n in ("Home-1-pengvin.zip", "Home-1.zip")])["main"] == "Home-1.zip"

# архив с одним README — не мод
assert g.hollow(archive("r/README.md", "r/.gitattributes"), 65536)
assert not g.hollow(archive("r/README.md", "r/main.luau"), 65536)

# GitHub не ответил — старая ссылка остаётся, исходники её не заменяют
m = dict(mod("lc1-foo", "Foo", "bar", "https://github.com/bar/foo"), gh={"repo": "bar/foo", "main": "https://x/foo.zip", "tag": "v1"})


def busy(repo):
    raise urllib.error.HTTPError(repo, 429, "busy", None, None)


g.release, real = busy, g.release
g.refresh(m, datetime.datetime(2026, 1, 1))
g.release = real
assert m["gh"]["main"] == "https://x/foo.zip" and "ghChecked" not in m

# один файл — одна страница, libertycity важнее, адрес дубля ведёт на неё
gh = {"main": "https://x/a.zip"}
kept, moved = b.dedupe([{"id": "ag-a", "site": "allgta6mods", "downloads": 9, "gh": gh}, {"id": "lc1-a", "site": "libertycity", "gh": gh},
                        {"id": "lc2-b", "site": "libertycity"}])
assert [x["id"] for x in kept] == ["lc1-a", "lc2-b"] and moved == {"ag-a": "lc1-a"}

# GTAHub: только тот же мод (целые слова в названии, один автор), а не похожий кусок слова
assert h.matches(mod("lc250348-homestead", "Homestead — 13 homes", "seven"), "seven/homestead")
assert not h.matches(mod("lc250348-homestead", "Homestead — 13 homes", "seven"), "other/homestead")
assert not h.matches(mod("lc250589-auto-turn-signal", "Auto Turn Signal — indicators", "x"), "PoeticInsanity/Indica")
assert not h.matches(mod("lc1-vice-city-map", "Vice City Map", "Bob"), "Michel/ViceCity")
assert h.matches(mod("lc250561-jf", "JF PC Native Controls & Phone", "=jF="), "jfmmm/jf-pc-native-controls")

# gta6repo: из ссылок страницы берётся репозиторий мода, а не загрузчика
page = ('<script type="application/ld+json">{"@graph":[{"@type":"SoftwareApplication","name":"Bigger Wallet [VISE]","author":{"name":"OpenSource"}}]}</script>'
        "https://github.com/ACDevkit/Kerosene https://github.com/ACDevkit/Kerosene https://github.com/huarata/BiggerWallet.")
assert r6.parse("https://gta6repo.com/mods/bigger-wallet", page)["repo"] == "huarata/BiggerWallet"
assert r6.parse("https://gta6repo.com/mods/x", "<html></html>")["repo"] == ""
print("ok")
