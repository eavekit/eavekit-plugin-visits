"""真正做事的函数：不认识 HTTP，也不提交，由接口或定时任务提交。"""

import hashlib
import re
import secrets
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects import postgresql, sqlite

from . import reader
from .store import count, mark, salt, seen

BATCH = 4_000_000  # 一次最多读这么多字节，约两万行
MOST = {"from": 200, "page": 1000}  # 一天最多记这么多个来源和页面，有人乱填也撑不大。多出来的只算进总次数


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


def _insert(db):
    return postgresql.insert if db.get_bind().dialect.name == "postgresql" else sqlite.insert


def _add(db, day: str, kind: str, name: str, number: int) -> None:
    put = _insert(db)(count).values(day=day, kind=kind, name=name, number=number)
    db.execute(put.on_conflict_do_update(index_elements=["day", "kind", "name"], set_={"number": count.c.number + put.excluded.number}))


def day_salt(db, day: str) -> str:
    """这一天的随机值，第一次用到时生成。"""
    db.execute(_insert(db)(salt).values(day=day, value=secrets.token_hex(32)).on_conflict_do_nothing())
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
        new, key = 0, day_salt(db, day)
        for who in sorted(mix(f"{key} {w}") for d, w in got.people if d == day):
            new += len(db.execute(_insert(db)(seen).values(day=day, tag=who).on_conflict_do_nothing().returning(seen.c.tag)).all())
        if new:
            _add(db, day, "people", "", new)


def follow(db, path: Path, hours: int, mine: set[str], mix: Callable[[str], str] = plain) -> bool:
    """接着上次读一批。返回还有没有没读完的。读到哪和数出来的一起提交，中途断了也不会数两遍。"""
    row, now = db.execute(select(mark).where(mark.c.path == str(path))).first(), reader.name(path)
    where, place, moved = path, 0, False
    if row and row.file == now:
        place = row.place if row.place <= path.stat().st_size else 0  # 变短了是被清空过，从头读
    elif row and (old := reader.older(path, row.file)):
        where, place, moved = old, row.place, True  # 换了新日志，旧的先读完
    lines, end = reader.read(where, place, BATCH)
    if lines:
        save(db, reader.tally(iter(lines), hours, mine), mix)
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


def look(db, day: str, days: int, top: int = 30) -> dict:
    """最近几天的。没人来的那天也列出来，是 0。"""
    first = before(day, days - 1)
    recent = (count.c.day >= first, count.c.day <= day)
    got = {(r.day, r.kind): r.number for r in db.execute(select(count).where(*recent, count.c.kind.in_(("all", "people", "bot"))))}
    every = [before(day, n) for n in range(days - 1, -1, -1)]

    def most(kind: str) -> list[dict]:
        total = func.sum(count.c.number)
        rows = db.execute(select(count.c.name, total.label("n")).where(*recent, count.c.kind == kind).group_by(count.c.name).order_by(total.desc(), count.c.name).limit(top))
        return [{"name": r.name, "number": int(r.n)} for r in rows]

    days = [{"day": d, "views": got.get((d, "all"), 0), "people": got.get((d, "people"), 0), "bots": got.get((d, "bot"), 0)} for d in every]
    return {"days": days, "since": db.scalar(select(func.min(count.c.day))) or "", "pages": most("page"), "sources": most("from")}
