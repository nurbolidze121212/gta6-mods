"""Самопроверка выбора файлов и дублей, без сети:  python tools/test_tools.py"""
import datetime
import hashlib
import io
import json
import os
import sys
import tempfile
import urllib.error
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_site as b  # noqa: E402
import find_on_gtahub as h  # noqa: E402
import github_releases as g  # noqa: E402
import scan_files as s  # noqa: E402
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
# одна часть разрезанного архива — не файл мода; сборки самой игры на сайт не идут
assert g.SKIP_ASSET.search("Game-win64.zip.001") and not g.SKIP_ASSET.search("Mod-1.0.100.zip")
assert b.visible([{"id": "x", "gh": {"repo": "s4mmydev/the-black-chicken", "main": "u"}}])[0] == []

# антивирус: «чисто» только при явном OK, неполная проверка — отдельно
assert s.parse("/t/0: OK\n/t/1: Win.Trojan.A-1 FOUND\n/t/2: Heuristics.Limits.Exceeded.MaxFiles FOUND\n/t/3: Can't open file ERROR") == {
    "0": ("ok", ""), "1": ("bad", "Win.Trojan.A-1"), "2": ("part", "")}
assert hashlib.sha256(s.EICAR.encode()).hexdigest() == "275a021bbfb6489e54d471899f7db9d1663fc695ec2fe2a2c4538aabf651fd0f"
day = datetime.date(2027, 1, 2)
assert s.due(None, "a", day) and s.due({"e": "b", "d": "2027-01-02"}, "a", day) and s.due({"e": "a", "d": "2026-12-01"}, "a", day)
assert not s.due({"e": "a", "d": "2027-01-01"}, "a", day)
scans = {"u": {"s": "ok", "d": "2027-01-02", "e": "a", "h": "f"}, "files/x.zip": {"s": "bad", "d": "2027-01-02", "e": "a", "h": "f", "t": "V"}}
assert b.scan_mark({"id": "m", "gh": {"main": "u"}}, {}, scans) == 1
assert b.scan_mark({"id": "m", "gh": {"main": "u"}}, {"m": ["files/x.zip"]}, scans) == "V"  # свой файл важнее ссылки
assert b.scan_mark({"id": "m", "gh": {"main": "new"}}, {}, scans) is None
assert b.scan_mark({"id": "m", "gh": {"main": "u"}}, {}, {"u": {"s": "part"}}) is None  # проверен не целиком — зелёной отметки нет
assert b.scan_mark({"id": "m", "gh": {"main": "u"}}, {}, {"u": {"s": "bad", "t": "V", "h": next(iter(b.CLEARED))}}) is None
picks = b._best_picks([{"id": i, "downloads": n, "av": av} for i, n, av in (("bad", 9, "V"), ("new", 5, None), ("ok", 1, 1))])
assert [x["id"] for x in picks] == ["ok", "new"]

# весь проход без сети: подменённый и не скачавшийся файл теряет старую отметку, не изменившийся — не перепроверяется
with tempfile.TemporaryDirectory() as d:
    s.STATE, s.EICAR = os.path.join(d, "s.json"), "harmless"
    old = {"s": "ok", "d": datetime.date.today().isoformat(), "e": "1", "h": "h"}
    json.dump({"same": old, "swapped": old, "removed": old}, open(s.STATE, "w"))
    s.live_files = lambda: dict.fromkeys(("same", "swapped", "new", "evil", "silent"), "Mod")
    s.probe = lambda u: None if u == "silent" else (9, "1" if u == "same" else "2")

    def fetch(u, path):
        assert u != "same"
        if u == "swapped":
            raise OSError("no file")
        open(path, "w").write(u)
        return "sha"
    s.fetch = fetch
    s.clam = lambda f: {n: ("bad", "V") if open(os.path.join(f, n)).read() in ("evil", "harmless") else ("ok", "") for n in os.listdir(f)}
    s.main(1)
    got = json.load(open(s.STATE))
    assert {u: r["s"] for u, r in got.items()} == {"same": "ok", "new": "ok", "evil": "bad"} and got["evil"]["t"] == "V"
    s.clam = lambda f: {}
    try:
        s.main(1)
        raise AssertionError("сломанный антивирус не замечен")
    except SystemExit:
        pass
print("ok")
