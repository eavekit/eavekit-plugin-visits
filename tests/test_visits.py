import gzip
import os
from types import SimpleNamespace

import pytest
from conftest import PG
from eavekit import Refuse
from eavekit.sql import is_mysql
from sqlalchemy import select, text

from eavekit_visits import reader, service, store

AGENT = "Mozilla/5.0 (X11) Firefox/140"
DAY = "2026-12-25"


def line(path="/", ip="1.1.1.1", at="25/Dec/2026:10:00:00 +0800", status=200, source="-", agent=AGENT, method="GET"):
    return f'{ip} - - [{at}] "{method} {path} HTTP/2.0" {status} 123 "{source}" "{agent}" "-"\n'


def day(site, kit, **more):
    with site.session() as db:
        return service.look(db, DAY, more.get("days", 1))


@pytest.fixture
def run(kit, site, tmp_path):
    path = tmp_path / "access.log"
    path.write_text("")
    site.stored |= {"visits_log": str(path), "visits_sites": "https://www.example.com", "visits_hours": 8, "visits_days": 365}
    plugin = kit.plugins[0]

    def go(text=""):
        with path.open("a") as f:
            f.write(text)
        with site.session() as db:
            plugin.follow(db)
        return day(site, kit)

    go.path = path
    return go


def test_since(run, kit, site):
    assert run()["since"] == ""
    assert run(line(at="20/Dec/2026:10:00:00 +0800") + line())["since"] == "2026-12-20"  # 不管这次看几天


def test_what_counts():
    got = reader.tally(iter([
        line("/post/a/?utm=1"), line("/post/a/index.html"), line("/%E5%85%B3%E4%BA%8E/", status=304),
        line("/a.css"), line("/x.png"), line("/none/", status=404), line("/", method="POST"),
        line("/", agent="Googlebot/2.1 (+http://www.google.com/bot.html)"), line("/", agent="-"), "乱七八糟\n",
    ]), 8, set())
    pages = {n: v for (_, kind, n), v in got.numbers.items() if kind == "page"}
    assert pages == {"/post/a/": 2, "/关于/": 1}
    assert got.numbers[DAY, "bot", ""] == 2 and got.numbers[DAY, "all", ""] == 3


def test_days_follow_the_time_zone():
    got = reader.tally(iter([line(at="24/Dec/2026:16:30:00 +0000"), line(at="25/Dec/2026:00:10:00 +0800"), line(at="24/Dec/2026:12:00:00 -0500")]), 8, set())
    assert got.numbers[DAY, "all", ""] == 3


def test_sources(run):
    got = run(line(source="https://www.google.com/search?q=secret") + line(source="https://example.com/a/") + line(source="http://[bad"))
    assert got["sources"] == [{"name": "google.com", "number": 1}]


def test_people_counted_once_across_batches(run):
    run(line() + line("/b/") + line(ip="2.2.2.2"))
    got = run(line("/c/") + line(ip="3.3.3.3"))
    assert got["days"][0] == {"day": DAY, "views": 5, "people": 3, "bots": 0}


def test_no_address_is_stored(run, site):
    run(line(ip="203.0.113.77"))
    with site.session() as db:
        everything = "".join(str(r) for t in store.meta.sorted_tables for r in db.execute(select(t)))
    assert "203.0.113.77" not in everything and AGENT not in everything and "Firefox/140" not in everything


def test_marks_need_the_value_of_the_day(run, site):
    """同一个人每天的标记不一样，来过和看过哪页的标记也不一样；随机值删了，标记就没有依据了。"""
    run(line() + line(at="24/Dec/2026:10:00:00 +0800"))
    with site.session() as db:
        assert len(set(db.scalars(select(store.salt.c.value)))) == 2 and len(set(db.scalars(select(store.seen.c.tag)))) == 4


def test_site_key_is_mixed_in(run, site, kit, monkeypatch):
    """光拿到数据库，用里面的随机值也算不出标记。"""
    vault = SimpleNamespace(tag=lambda use, text: service.plain(f"站点的密钥 {use} {text}"))
    monkeypatch.setattr(kit.plugins[0].kit, "service", lambda name: vault if name == "vault" else None)
    run(line())
    with site.session() as db:
        value, tags = db.scalar(select(store.salt.c.value)), set(db.scalars(select(store.seen.c.tag)))
    assert tags == {vault.tag("visits", f"{value} 1.1.1.1 {AGENT}{more}") for more in ("", "\n/")}


@pytest.mark.skipif(not PG, reason="SQLite 没有这种表")
def test_temporary_tables_stay_out_of_backups(site, kit):
    with site.session() as db:
        if is_mysql(db):
            told = db.scalars(text("SELECT table_name FROM information_schema.tables WHERE table_schema = DATABASE() AND table_comment = '不进备份'"))
            assert set(told) == {"visits_seen", "visits_salt"}
            return
        kinds = dict(db.execute(text("SELECT relname, relpersistence::text FROM pg_class WHERE relkind = 'r' AND relname LIKE 'visits_%'")).all())
    assert kinds == {"visits_seen": "u", "visits_salt": "u", "visits_count": "p", "visits_mark": "p"}


def test_old_marks_go_when_upgrading(run, site):
    run(line())
    with site.session() as db:
        store.keep_out_of_backups(db)
        db.commit()
        assert db.execute(select(store.seen)).all() == []


def test_half_a_line_waits(run):
    whole = line()
    assert run(whole + whole[:30])["days"][0]["views"] == 1
    assert run(whole[30:])["days"][0]["views"] == 2
    assert run()["days"][0]["views"] == 2


def test_new_log_every_day(run):
    run(line())
    with run.path.open("a") as f:  # 换日志前最后写的一行还没读
        f.write(line("/late/"))
    os.rename(run.path, f"{run.path}-20261225")
    run.path.write_text(line("/new/"))
    got = run()
    assert got["days"][0]["views"] == 3
    assert run()["days"][0]["views"] == 3


def test_old_log_already_packed(run):
    run(line())
    with gzip.open(f"{run.path}-1.gz", "wb") as f:
        f.write(b"x")
    os.rename(run.path, f"{run.path}.away.gz")
    run.path.write_text(line())
    assert run()["days"][0]["views"] == 2


def test_emptied_log(run):
    run(line() * 3)
    run.path.write_text(line())
    assert run()["days"][0]["views"] == 4


def test_many_batches(run, monkeypatch):
    monkeypatch.setattr(service, "BATCH", 1000)
    text = line() * 40
    run(text)
    for _ in range(6):
        got = run()
    assert got["days"][0]["views"] == 40


def test_too_many_sources(run, monkeypatch):
    monkeypatch.setitem(service.MOST, "from", 3)
    run("".join(line(source=f"https://s{i}.net/") for i in range(9)))
    assert len(run(line(source="https://t.net/") + line(source="https://s0.net/"))["sources"]) == 3


def test_missing_log_is_reported(run, kit, site):
    run.path.unlink()
    with site.session() as db:
        kit.plugins[0].follow(db)
        assert "无法读取" in kit.plugins[0].checks(db)["visits log"]


def test_sweep(run, site):
    run(line(at="01/Jan/2025:10:00:00 +0800") + line())
    with site.session() as db:
        service.sweep(db, "2026-12-27", 365)
        db.commit()
        assert db.execute(select(store.seen)).all() == db.execute(select(store.salt)).all() == []
        assert set(db.scalars(select(store.count.c.day))) == {DAY}


def test_own_site_for_links():
    for told, want in {"https://www.example.com, example.com": "https://www.example.com", "www.example.com，b.com": "https://www.example.com", "http://127.0.0.1:8000/x": "http://127.0.0.1:8000",
                       "": "", "javascript:alert(1)": "", "javascript://a.com": "https://a.com", 'a"b.com': ""}.items():
        assert service.home(told) == want


def test_page(client):
    got = client.get("/visits?days=7").json()
    assert got["on"] is False and len(got["days"]) == 7
    assert client.get("/visits?days=0").status_code == 422
    assert client.get("/visits", headers={"x-can": ""}).status_code in (401, 403)


def test_same_page_written_differently():
    got = reader.tally(iter([line(p) for p in ("/a/", "//a/", "/./a/", "/b/../a//", "/a/index.html", "/a/%00")]), 8, set())
    assert {n: v for (_, kind, n), v in got.numbers.items() if kind == "page"} == {"/a/": 6}
    assert [reader.page(p) for p in ("/", "//", "/../", "/x.html", "/x.html/")] == ["/", "/", "/", "/x.html", "/x.html/"]


def test_made_up_pages_do_not_fill_the_table(run, monkeypatch):
    monkeypatch.setitem(service.MOST, "page", 3)
    run(line("/") + line("/a/"))
    got = run("".join(line(f"/{n}/") for n in range(20)) + line("/"))
    assert len(got["pages"]) == 3 and got["days"][0]["views"] == 23
    assert {p["name"]: p["number"] for p in got["pages"]}["/"] == 2


def test_numbers_have_limits(kit, run, site):
    """太大的数设置页不收，已经存着的当没填，页面和定时任务都照常。"""
    for key, bad in (("visits_hours", 10**9), ("visits_hours", -13), ("visits_days", 0), ("visits_days", 10**9)):
        with pytest.raises(Refuse):
            kit.clean_setting(key, bad)
    site.stored |= {"visits_hours": 10**9, "visits_days": 10**9}
    run(line())
    for hours, days in ((-12, 1), (14, 3650)):
        site.stored |= {"visits_hours": hours, "visits_days": days}
        with site.session() as db:
            kit.plugins[0].sweep(db)
        run(line())


# ---------------- 0.1.12 ----------------


def test_each_page_by_day(run, client, monkeypatch):
    """同一个人看同一页几次只算一个，分几批读也一样；两页各算各的。"""
    monkeypatch.setattr(service, "today", lambda hours: DAY)
    run(line("/a/") * 2 + line("/a/", ip="2.2.2.2") + line("/b/"))
    run(line("/a/") + line("/a/", at="24/Dec/2026:10:00:00 +0800"))
    got = client.get("/visits/page", params={"path": "/a/", "days": 3}).json()["days"]
    assert got == [{"day": "2026-12-23", "views": 0, "people": 0}, {"day": "2026-12-24", "views": 1, "people": 1}, {"day": DAY, "views": 4, "people": 2}]
    assert client.get("/visits/page", params={"path": "/没有/"}).json()["days"][-1]["views"] == 0
    assert client.get("/visits/page").status_code == 422
    for path in ("/visits/page?path=/a/", "/visits/pages"):
        assert client.get(path, headers={"x-can": ""}).status_code == 403


def test_pages_beyond_the_cap_leave_no_marks(run, site, monkeypatch):
    monkeypatch.setitem(service.MOST, "page", 3)
    run("".join(line(f"/{n}/") for n in range(20)))
    with site.session() as db:
        assert len(db.execute(select(store.seen)).all()) == 1 + 3
        assert len(db.execute(select(store.count).where(store.count.c.kind == "reader")).all()) == 3


def test_more_pages(run, client, monkeypatch):
    monkeypatch.setattr(service, "today", lambda hours: DAY)
    run("".join(line(f"/{n:03}/") for n in range(90)))
    first, second = client.get("/visits").json()["pages"], client.get("/visits/pages?skip=30").json()
    third = client.get("/visits/pages?skip=80").json()
    assert (len(first), len(second["pages"]), second["more"], len(third["pages"]), third["more"]) == (30, 50, True, 10, False)
    assert len({p["name"] for p in first + second["pages"] + third["pages"]}) == 90


def test_days_from_the_old_version(run, site):
    """旧版只记了次数：那天每页的人数是空的，不能说成 0；设备和时段告诉页面从哪天算起。"""
    with site.session() as db:
        for kind, name in (("all", ""), ("people", ""), ("page", "/")):
            service._add(db, "2026-12-24", kind, name, 5)
        db.commit()
    run(line())
    with site.session() as db:
        assert service.page(db, DAY, 2, "/") == [{"day": "2026-12-24", "views": 5, "people": None}, {"day": DAY, "views": 1, "people": 1}]
        assert service.look(db, DAY, 2)["finer"] == DAY and service.look(db, DAY, 1)["finer"] == ""


def test_compared_with_the_days_before(run, site, kit):
    run(line(at="22/Dec/2026:10:00:00 +0800") * 3 + line(at="23/Dec/2026:10:00:00 +0800") + line() * 2)
    assert day(site, kit, days=2)["was"] == {"views": 4, "people": 2, "bots": 0}
    assert day(site, kit, days=3)["was"] is None  # 前三天从半截才开始有数


@pytest.mark.parametrize(("agent", "want"), [
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36 Edg/140.0.0.0", ("desktop", "Edge", "Windows")),
    ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15", ("desktop", "Safari", "macOS")),
    ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/140.0 Mobile/15E148 Safari/604.1", ("mobile", "Chrome", "iOS")),
    ("Mozilla/5.0 (iPad; CPU OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1", ("tablet", "Safari", "iOS")),
    ("Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36", ("mobile", "Chrome", "Android")),
    ("Mozilla/5.0 (Linux; Android 13; SM-X700) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/25.0 Chrome/121.0.0.0 Safari/537.36", ("tablet", "Samsung", "Android")),
    ("Mozilla/5.0 (Linux; Android 14; X) Chrome/130.0 Mobile Safari/537.36 MQQBrowser/6.2 MicroMessenger/8.0.50 NetType/WIFI", ("mobile", "WeChat", "Android")),
    ("Mozilla/5.0 (Phone; OpenHarmony 5.0) Chrome/114.0.0.0 Safari/537.36 ArkWeb/4.1 Mobile HuaweiBrowser/5.0", ("mobile", "Huawei", "HarmonyOS")),
    ("Mozilla/5.0 (Windows NT 6.1; Trident/7.0; Tablet PC 2.0; rv:11.0) like Gecko", ("desktop", "IE", "Windows")),
    (AGENT, ("desktop", "Firefox", "Linux")), ("Something/1.0", ("other", "other", "other")),
])
def test_devices(agent, want):
    assert reader.device(agent) == want


def test_devices_and_hours_add_up(run):
    got = run(line() * 2 + line(at="24/Dec/2026:16:30:00 +0000") + line(agent="Mozilla/5.0 (iPhone) Mobile Safari/604") + line(agent="Googlebot"))
    assert got["devices"] == [{"name": "desktop", "number": 3}, {"name": "mobile", "number": 1}]
    assert got["browsers"][0] == {"name": "Firefox", "number": 3} and got["systems"][0] == {"name": "Linux", "number": 3}
    assert (len(got["hours"]), got["hours"][0], got["hours"][10], sum(got["hours"])) == (24, 1, 3, got["days"][0]["views"])


def test_not_found(run):
    lost = lambda path="/gone/", **more: line(path, status=404, **more)
    got = run(lost(source="https://example.com/a/") * 2 + lost(source="https://b.net/") + lost() + lost("/x.php") + lost("/y.png") + lost(agent="Googlebot") + lost(method="POST"))
    assert got["lost"] == [{"name": "/gone/", "number": 4, "inside": 2, "outside": 1}]
    assert got["days"][0] == {"day": DAY, "views": 0, "people": 0, "bots": 0} and got["pages"] == got["sources"] == []


def test_scanners_do_not_push_out_real_ones(run, site):
    """乱扫的占满了自己那份，自己网站里点坏的照样记得下。"""
    run("".join(line(f"/scan{n}/", status=404) for n in range(300)))
    got = run(line("/gone/", status=404, source="https://example.com/"))
    with site.session() as db:
        assert len(db.execute(select(store.count)).all()) == service.MOST["lost"] + 1
        assert {"name": "/gone/", "number": 1, "inside": 1, "outside": 0} in service.lost(db, DAY, 1, top=500)
    assert len(got["lost"]) == 30


def test_extra_addresses(run, site, kit):
    """命中的不算浏览量，状态是 200 和 304 才算。名字现在才配，改了名字以前的也跟着变。"""
    site.stored["visits_extra"] = "/assets/play-*.js=小游戏 *， /down/*=下载,/feed.html"
    play = line("/assets/play-snake.js?v=1") + line("/assets/play-snake.js", status=304) + line("/assets/play-go.js")
    run(play + line("/assets/play-no.js", status=404) + line("/assets/main.js") + line("/assets/play-a/b.js") + line("/assets/play-go.js", agent="Googlebot")
        + line("/down/a.zip") + line("/down/b.zip") + line("/feed.html") + line("/"))

    def look():
        with site.session() as db:
            return service.look(db, DAY, 1, reader.rules(site.stored["visits_extra"])[0])

    got = look()
    assert got["extras"] == [{"name": "下载", "number": 2}, {"name": "小游戏 snake", "number": 2}, {"name": "/feed.html", "number": 1}, {"name": "小游戏 go", "number": 1}]
    assert got["days"][0] == {"day": DAY, "views": 1, "people": 1, "bots": 0} and [p["name"] for p in got["pages"]] == ["/"]
    site.stored["visits_extra"] = "/assets/play-*.js=游戏"
    assert look()["extras"] == [{"name": "游戏", "number": 3}]
    site.stored["visits_extra"] = ""
    assert look()["extras"] == []


def test_rules_that_make_no_sense(client, site):
    site.stored["visits_extra"] = "a.js=甲，/*/*/*/*=乙, /ok.js＝丙,,"
    assert client.get("/visits").json()["odd"] == ["a.js=甲", "/*/*/*/*=乙"]
    (rule,), _ = reader.rules(site.stored["visits_extra"])
    assert rule.label("/ok.js") == "丙" and rule.label("/okxjs") is None


def test_owner_is_left_out(run, site):
    """只认最后一栏。没有这一栏的日志照旧能读；空的那一栏是 -，填成它也不能谁都不数。"""
    mine = lambda mark, **more: line(**more).rstrip("\n") + f" {mark}\n"
    site.stored["visits_owner"] = "me"
    got = run(mine('"me"') + mine("me") + mine("me", status=404) + mine('"-"') + mine('"me" "x"') + mine('"not me"') + line() + line(agent=f'{AGENT} me'))
    assert got["days"][0]["views"] == 5 and got["lost"] == []
    for told in ("-", '"-"', "", "  "):
        site.stored["visits_owner"] = told
        assert run(line())["days"][0]["views"] == (got := {"days": [{"views": got["days"][0]["views"] + 1}]})["days"][0]["views"]


def test_in_english(run, kit, site):
    """日志和存的是中文，英文的人看到英文。"""
    run.path.unlink()
    with site.session() as db:
        kit.plugins[0].follow(db)
        assert kit.plugins[0].checks(db)["visits log"].to("en").startswith("Couldn't read the website's access log")
