"""真正做事的函数：不认识 HTTP，也不提交，由接口或定时任务提交。"""

import hashlib
import re
import secrets
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

from eavekit import sql
from sqlalchemy import delete, func, select, update

from . import reader
from .store import count, mark, salt, seen

BATCH = 4_000_000  # 一次最多读这么多字节，约两万行
# 一天最多记这么多个，有人乱填也撑不大。多出来的页面和来源只算进总次数，404 地址和自定义统计地址不再记
# 404 地址分三种各有各的上限：乱扫的一般不写从哪来，占不掉自己网站里点坏的那些
MOST = {"from": 200, "page": 1000, "lost": 100, "lost_in": 100, "lost_out": 100, "extra": 500}


def today(hours: int) -> str:
    return (datetime.now(UTC) + timedelta(hours=hours)).date().isoformat()


def before(day: str, days: int) -> str:
    return (datetime.fromisoformat(day) - timedelta(days=days)).date().isoformat()


def home(sites: str) -> str:
    """填的第一个网址，页面拿它拼链接。只留协议和域名，没写协议就当 https。"""
    first = sites.replace("，", ",").split(",")[0].strip()
    scheme, _, rest = first.rpartition("://")
    host = rest.split("/")[0]
    return f"{'http' if scheme.lower() == 'http' else 'https'}://{host}" if re.fullmatch(r"[\w.-]+(:\d+)?", host) else ""


def _add(db, day: str, kind: str, name: str, number: int) -> None:
    sql.put(db, count, {"day": day, "kind": kind, "name": name, "number": number}, plus=["number"])


def day_salt(db, day: str) -> str:
    """这一天的随机值，第一次用到时生成。"""
    sql.add(db, salt, {"day": day, "value": secrets.token_hex(32)})
    return db.scalar(select(salt.c.value).where(salt.c.day == day))


def plain(text: str) -> str:
    return hashlib.blake2b(text.encode(), digest_size=16).hexdigest()


def save(db, got: reader.Tally, mix: Callable[[str], str] = plain) -> None:
    """把数出来的加进去。mix 把当天的随机值和“谁”搅成标记。"""
    known: dict[tuple[str, str], set[str]] = {}
    for (day, kind, name), number in sorted(got.numbers.items(), key=lambda n: (n[0][:2], -n[1])):
        if kind in MOST:
            if (day, kind) not in known:
                known[day, kind] = set(db.scalars(select(count.c.name).where(count.c.day == day, count.c.kind == kind)))
            if name not in known[day, kind] and len(known[day, kind]) >= MOST[kind]:
                continue
            known[day, kind].add(name)
        _add(db, day, kind, name, number)
    for day in {d for d, _ in got.people}:
        key = day_salt(db, day)
        new = sql.add(db, seen, *({"day": day, "tag": who} for who in sorted(mix(f"{key} {w}") for d, w in got.people if d == day)))
        if new:
            _add(db, day, "people", "", new)
        # 每一页的人数。标记里混进了网页的地址，和上面的不会一样，两页之间也对不上
        pages = defaultdict(list)
        for d, path, who in got.readers:
            if d == day and path in known[day, "page"]:
                pages[path].append({"day": day, "tag": mix(f"{key} {who}\n{path}")})
        for path, tags in sorted(pages.items()):
            if new := sql.add(db, seen, *sorted(tags, key=lambda t: t["tag"])):
                _add(db, day, "reader", path, new)


def follow(db, path: Path, hours: int, mine: set[str], mix: Callable[[str], str] = plain, extra: Sequence[reader.Rule] = (), owner: str = "") -> bool:
    """接着上次读一批。返回还有没有没读完的。读到哪和数出来的一起提交，中途断了也不会数两遍。"""
    row, now = db.execute(select(mark).where(mark.c.path == str(path))).first(), reader.name(path)
    where, place, moved = path, 0, False
    if row and row.file == now:
        place = row.place if row.place <= path.stat().st_size else 0  # 变短了是被清空过，从头读
    elif row and (old := reader.older(path, row.file)):
        where, place, moved = old, row.place, True  # 换了新日志，旧的先读完
    lines, end = reader.read(where, place, BATCH)
    if lines:
        save(db, reader.tally(lines, hours, mine, extra, owner), mix)
    if moved and end == place:  # 旧的读完了，下一批从新的开头读
        file, end, more = now, 0, True
    else:
        file, more = reader.name(where), moved or end - place >= BATCH // 2
    if row:
        db.execute(update(mark).where(mark.c.path == str(path)).values(file=file, place=end))
    else:
        db.execute(mark.insert().values(path=str(path), file=file, place=end))
    return more


def sweep(db, day: str, keep: int) -> None:
    """今天和昨天以外的标记和随机值删掉，太久的数也删掉。"""
    for table in (seen, salt):
        db.execute(delete(table).where(table.c.day < before(day, 1)))
    db.execute(delete(count).where(count.c.day < before(day, keep)))


def _every(day: str, days: int) -> list[str]:
    return [before(day, n) for n in range(days - 1, -1, -1)]


def _most(db, day: str, days: int, *kinds: str, top: int | None = 30, skip: int = 0) -> list[dict]:
    """这几天里次数最多的，几种 kind 加在一起。top 是空的就全给。"""
    total = func.sum(count.c.number)
    rows = db.execute(select(count.c.name, total.label("n")).where(count.c.day >= before(day, days - 1), count.c.day <= day, count.c.kind.in_(kinds))
                      .group_by(count.c.name).order_by(total.desc(), count.c.name).limit(top).offset(skip or None))
    return [{"name": r.name, "number": int(r.n)} for r in rows]


def look(db, day: str, days: int, extra: Sequence[reader.Rule] = ()) -> dict:
    """最近几天的。没人来的那天也列出来，是 0。"""
    first, since = before(day, days - 1), db.scalar(select(func.min(count.c.day))) or ""
    recent, start = (count.c.day >= first, count.c.day <= day), before(first, days)
    got = {(r.day, r.kind): r.number for r in db.execute(select(count).where(count.c.day >= start, count.c.day <= day, count.c.kind.in_(("all", "people", "bot"))))}

    def sums(every: list[str]) -> list[dict]:
        return [{"day": d, "views": got.get((d, "all"), 0), "people": got.get((d, "people"), 0), "bots": got.get((d, "bot"), 0)} for d in every]

    was = sums(_every(before(first, 1), days))
    hours = {r["name"]: r["number"] for r in _most(db, day, days, "hour")}
    began = {kind: db.scalar(select(func.min(count.c.day)).where(*recent, count.c.kind == kind)) for kind in ("all", "hour")}
    return {
        "days": sums(_every(day, days)), "since": since,
        # 前面同样长的一段。从半截才开始有数的比了不准，不给
        "was": {k: sum(d[k] for d in was) for k in ("views", "people", "bots")} if since and since <= start else None,
        "pages": _most(db, day, days, "page"), "sources": _most(db, day, days, "from"),
        "devices": _most(db, day, days, "device"), "browsers": _most(db, day, days, "browser"), "systems": _most(db, day, days, "system"),
        "hours": [hours.get(f"{h:02}", 0) for h in range(24)] if hours else [],
        # 旧版只数了次数的那些天没有设备和时段，告诉页面这几样从哪天算起
        "finer": began["hour"] if began["hour"] and began["hour"] != began["all"] else "",
        "lost": lost(db, day, days), "extras": extras(db, day, days, extra),
    }


def lost(db, day: str, days: int, top: int = 30) -> list[dict]:
    """404 地址：一共几次，其中从自己网站点的、从别的网站点的各几次。剩下的是没写从哪来的。"""
    most = _most(db, day, days, "lost", "lost_in", "lost_out", top=top)
    rows = db.execute(select(count.c.name, count.c.kind, func.sum(count.c.number).label("n"))
                      .where(count.c.day >= before(day, days - 1), count.c.day <= day, count.c.kind.in_(("lost_in", "lost_out")), count.c.name.in_([r["name"] for r in most]))
                      .group_by(count.c.name, count.c.kind))
    split = {(r.name, r.kind): int(r.n) for r in rows}
    return [r | {"inside": split.get((r["name"], "lost_in"), 0), "outside": split.get((r["name"], "lost_out"), 0)} for r in most]


def extras(db, day: str, days: int, extra: Sequence[reader.Rule]) -> list[dict]:
    """自定义统计地址。库里存的是地址，名字现在才配上，改了名字以前的也跟着变。同名的加在一起。"""
    out: Counter = Counter()
    for r in _most(db, day, days, "extra", top=None) if extra else ():
        if (name := next((n for x in extra if (n := x.label(r["name"])) is not None), None)) is not None:
            out[name] += r["number"]
    return [{"name": name, "number": n} for name, n in sorted(out.items(), key=lambda x: (-x[1], x[0]))]


def pages(db, day: str, days: int, skip: int, top: int = 50) -> dict:
    """总榜后面的，一次给 50 个。"""
    got = _most(db, day, days, "page", top=top + 1, skip=skip)
    return {"pages": got[:top], "more": len(got) > top}


def page(db, day: str, days: int, path: str) -> list[dict]:
    """一个网页每天的次数和人数。旧版没数每页的人，那几天的人数是空的。"""
    rows = db.execute(select(count).where(count.c.day >= before(day, days - 1), count.c.day <= day, count.c.kind.in_(("page", "reader")), count.c.name == path))
    got = {(r.day, r.kind): r.number for r in rows}
    return [{"day": d, "views": (views := got.get((d, "page"), 0)), "people": got.get((d, "reader"), None if views else 0)} for d in _every(day, days)]
