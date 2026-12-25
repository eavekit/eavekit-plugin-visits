"""认日志：一行里有没有人在看网页。不碰数据库。"""

import posixpath
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import unquote, urlsplit

# nginx 自带的 combined 写法，后面多几栏也行：地址 - 用户 [时间] "请求" 状态 大小 "从哪来" "浏览器"
LINE = re.compile(r'(\S+) \S+ \S+ \[([^\]]+)\] "([A-Z]+) (\S+)[^"]*" (\d{3}) \S+ "([^"]*)" "([^"]*)"')
BOT = re.compile(r"bot|spider|crawl|slurp|fetch|monitor|preview|headless|lighthouse|python|curl|wget|java/|go-http|okhttp|axios|scan|http[-_ ]?client|https?://", re.I)
MONTHS = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}


@dataclass
class Tally:
    """一批日志数出来的。people 是 {(日期, 地址和浏览器)}，只在内存里。"""

    numbers: Counter = field(default_factory=Counter)
    people: set = field(default_factory=set)


def when(text: str) -> datetime:
    """25/Dec/2026:13:05:30 +0800。不用 strptime，它跟着系统语言认月份，也慢。"""
    day, month, rest = text.split("/")
    year, hour, minute, second = rest[:13].split(":")[0], *rest[5:13].split(":")
    sign, zone = -1 if rest[14] == "-" else 1, rest[15:19]
    return datetime(int(year), MONTHS[month], int(day), int(hour), int(minute), int(second), tzinfo=UTC) - sign * timedelta(hours=int(zone[:2]), minutes=int(zone[2:]))


def page(target: str) -> str:
    """网页的地址，去掉问号后面的。图片、样式这些不是网页，返回空。"""
    path = unquote(target.split("?")[0].split("#")[0], errors="replace").replace("\0", "")
    path = path.removesuffix("index.html")
    if not path.startswith("/") or not path.endswith(("/", ".html")):
        return ""
    # //a/./b/ 和 /a/b/ 打开的是同一页，合成一种写法
    clean = "/" + posixpath.normpath(path).lstrip("/")
    return (clean + "/" if path.endswith("/") and clean != "/" else clean)[:300]


def tally(lines: Iterator[str], hours: int, mine: set[str]) -> Tally:
    """数一批日志。mine 是自己网站的域名，从自己的页面点过来的不算来源。"""
    out, zone = Tally(), timedelta(hours=hours)
    for line in lines:
        if not (m := LINE.match(line)):
            continue
        ip, at, method, target, status, source, agent = m.groups()
        # 304 是浏览器问过没变，也是有人在看
        if method != "GET" or status not in ("200", "304") or not (path := page(target)):
            continue
        try:
            day = (when(at) + zone).date().isoformat()
        except (ValueError, KeyError, IndexError):
            continue
        if agent in ("", "-") or BOT.search(agent):
            out.numbers[day, "bot", ""] += 1
            continue
        out.numbers[day, "all", ""] += 1
        out.numbers[day, "page", path] += 1
        out.people.add((day, f"{ip} {agent}"))
        try:
            host = (urlsplit(source).hostname or "").removeprefix("www.")
        except ValueError:
            host = ""
        if host and host not in mine:
            out.numbers[day, "from", host[:300]] += 1
    return out


def name(path: Path) -> str:
    """认出是不是同一个文件。换日志时旧的会改名，编号不变。"""
    s = path.stat()
    return f"{s.st_dev}-{s.st_ino}"


def older(path: Path, file: str) -> Path | None:
    """上次读的那个文件改名以后在哪，压缩过的就不找了。"""
    for p in path.parent.glob(f"{path.name}*"):
        if p != path and p.suffix != ".gz" and p.is_file() and name(p) == file:
            return p
    return None


def read(path: Path, place: int, most: int) -> tuple[list[str], int]:
    """从 place 往后读最多 most 字节，只要整行。返回这些行和新的位置。"""
    with path.open("rb") as f:
        f.seek(place)
        part = f.read(most)
    end = part.rfind(b"\n") + 1
    if not end and len(part) == most:  # 一行比整批还长，跳过去，不然永远停在这里
        end = most
    return part[:end].decode("utf-8", "replace").splitlines(), place + end
