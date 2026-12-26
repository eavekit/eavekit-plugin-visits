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
    assert "203.0.113.77" not in everything and "Firefox" not in everything


def test_marks_need_the_value_of_the_day(run, site):
    """同一个人每天的标记不一样；随机值删了，标记就没有依据了。"""
    run(line() + line(at="24/Dec/2026:10:00:00 +0800"))
    with site.session() as db:
        assert len(set(db.scalars(select(store.salt.c.value)))) == len(set(db.scalars(select(store.seen.c.tag)))) == 2


def test_site_key_is_mixed_in(run, site, kit, monkeypatch):
    """光拿到数据库，用里面的随机值也算不出标记。"""
    vault = SimpleNamespace(tag=lambda use, text: service.plain(f"站点的密钥 {use} {text}"))
    monkeypatch.setattr(kit.plugins[0].kit, "service", lambda name: vault if name == "vault" else None)
    run(line())
    with site.session() as db:
        value, tag = db.scalar(select(store.salt.c.value)), db.scalar(select(store.seen.c.tag))
    assert tag != service.plain(f"{value} 1.1.1.1 {AGENT}") and tag == vault.tag("visits", f"{value} 1.1.1.1 {AGENT}")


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
        assert "读不到" in kit.plugins[0].checks(db)["visits log"]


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
