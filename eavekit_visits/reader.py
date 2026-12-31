"""认日志：一行里有没有人在看网页。不碰数据库。"""

import posixpath
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urlsplit

# nginx 自带的 combined 写法，后面多几栏也行：地址 - 用户 [时间] "请求" 状态 大小 "从哪来" "浏览器"
LINE = re.compile(r'(\S+) \S+ \S+ \[([^\]]+)\] "([A-Z]+) (\S+)[^"]*" (\d{3}) \S+ "([^"]*)" "([^"]*)"')
BOT = re.compile(r"bot|spider|crawl|slurp|fetch|monitor|preview|headless|lighthouse|python|curl|wget|java/|go-http|okhttp|axios|scan|http[-_ ]?client|https?://", re.I)
# 从浏览器自己报的名字认，先写的先认：套着别家内核的（微信、Edge 都带着 Chrome 的字样）排前面。左边的名字存进数据库，定了就不改
SYSTEMS = [(name, re.compile(rule)) for name, rule in (
    ("HarmonyOS", "HarmonyOS|OpenHarmony"), ("Windows", "Windows"), ("iOS", "iPhone|iPad|iPod"), ("Android", "Android"),
    ("ChromeOS", "CrOS"), ("macOS", "Macintosh|Mac OS X"), ("Linux", "Linux|X11"))]
BROWSERS = [(name, re.compile(rule)) for name, rule in (
    ("WeChat", "MicroMessenger"), ("QQ", r"QQBrowser| QQ/"), ("UC", "UCBrowser|UCWEB"), ("Baidu", "baiduboxapp|BIDUBrowser"), ("Xiaomi", "MiuiBrowser"),
    ("Huawei", "HuaweiBrowser"), ("vivo", "VivoBrowser"), ("OPPO", "HeyTapBrowser"), ("Samsung", "SamsungBrowser"), ("Edge", r"Edg(e|A|iOS)?/"),
    ("Opera", r"OPR/|Opera"), ("Firefox", "Firefox|FxiOS"), ("IE", "MSIE|Trident"), ("Chrome", "Chrome|CriOS|Chromium"), ("Safari", "Safari/|iPhone|iPad"))]
MONTHS = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}


@dataclass
class Tally:
    """一批日志数出来的。people 是 {(日期, 地址和浏览器)}，readers 是 {(日期, 网页, 地址和浏览器)}，都只在内存里。"""

    numbers: Counter = field(default_factory=Counter)
    people: set = field(default_factory=set)
    readers: set = field(default_factory=set)


@dataclass(frozen=True)
class Rule:
    """一条自定义统计地址。写法里的 * 是一段不带斜杠的字，名字里的 * 换成它。"""

    match: re.Pattern
    name: str

    def label(self, path: str) -> str | None:
        """这个地址显示成什么，不归这条管就是空。"""
        if not (m := self.match.fullmatch(path)):
            return None
        parts = iter(m.groups())
        return re.sub(r"\*", lambda _: next(parts, ""), self.name) if self.name else path


def rules(told: str) -> tuple[list[Rule], list[str]]:
    """把设置里的「地址=名字, 地址=名字」拆开。返回认得的，和看不懂的原文。"""
    good, bad = [], []
    for one in filter(None, (x.strip() for x in re.split(r"[,，\n]", told))):
        path, _, name = (x.strip() for x in one.replace("＝", "=").partition("="))
        if not path.startswith("/") or path.count("*") > 3:  # * 太多，一个地址要试很多遍
            bad.append(one)
        else:
            good.append(Rule(re.compile("([^/]*)".join(map(re.escape, path.split("*"))), re.S), name))
    return good, bad


def when(text: str) -> datetime:
    """25/Dec/2026:13:05:30 +0800。不用 strptime，它跟着系统语言认月份，也慢。"""
    day, month, rest = text.split("/")
    year, hour, minute, second = rest[:13].split(":")[0], *rest[5:13].split(":")
    sign, zone = -1 if rest[14] == "-" else 1, rest[15:19]
    return datetime(int(year), MONTHS[month], int(day), int(hour), int(minute), int(second), tzinfo=UTC) - sign * timedelta(hours=int(zone[:2]), minutes=int(zone[2:]))


def plain(target: str) -> str:
    """去掉问号后面的，百分号还原成字。"""
    return unquote(target.split("?")[0].split("#")[0], errors="replace").replace("\0", "")


def tidy(path: str) -> str:
    """//a/./b/ 和 /a/b/ 打开的是同一个，合成一种写法。"""
    clean = "/" + posixpath.normpath(path).lstrip("/")
    return (clean + "/" if path.endswith("/") and clean != "/" else clean)[:300]


def page(target: str) -> str:
    """网页的地址。图片、样式这些不是网页，返回空。"""
    path = plain(target).removesuffix("index.html")
    return tidy(path) if path.startswith("/") and path.endswith(("/", ".html")) else ""


@lru_cache(4096)
def device(agent: str) -> tuple[str, str, str]:
    """设备、浏览器、操作系统，认不出的是 other。"""
    system, browser = (next((name for name, rule in some if rule.search(agent)), "other") for some in (SYSTEMS, BROWSERS))
    if system in ("Windows", "macOS", "ChromeOS", "Linux") or "(PC;" in agent:
        return "desktop", browser, system
    if "iPad" in agent or "Tablet" in agent or (system == "Android" and "Mobile" not in agent):
        return "tablet", browser, system
    return "other" if system == "other" else "mobile", browser, system


def tally(lines: Iterable[str], hours: int, mine: set[str], extra: Sequence[Rule] = (), owner: str = "") -> Tally:
    """数一批日志。mine 是自己网站的域名，从自己的页面点过来的不算来源。extra 是自定义统计地址，owner 是站长标记。"""
    out, zone = Tally(), timedelta(hours=hours)
    for line in lines:
        if not (m := LINE.match(line)):
            continue
        ip, at, method, target, status, source, agent = m.groups()
        # 304 是浏览器问过没变，也是有人在看
        if method != "GET" or status not in ("200", "304", "404"):
            continue
        # 标记只认最后一栏，加不加引号都行
        if owner and line[m.end():].rstrip().endswith((f' "{owner}"', f" {owner}")):
            continue
        path, lost = page(target), status == "404"
        other = tidy(plain(target)) if extra and not lost and target.startswith("/") else ""
        if other and not any(r.label(other) is not None for r in extra):
            other = ""
        if not path and not other:
            continue
        try:
            at_home = when(at) + zone
        except (ValueError, KeyError, IndexError):
            continue
        day = at_home.date().isoformat()
        if agent in ("", "-") or BOT.search(agent):
            if not lost and not other:
                out.numbers[day, "bot", ""] += 1
            continue
        if other:
            out.numbers[day, "extra", other] += 1
            continue
        try:
            host = (urlsplit(source).hostname or "").removeprefix("www.")
        except ValueError:
            host = ""
        if lost:
            out.numbers[day, "lost_in" if host in mine else "lost_out" if host else "lost", path] += 1
            continue
        out.numbers[day, "all", ""] += 1
        out.numbers[day, "page", path] += 1
        out.numbers[day, "hour", f"{at_home.hour:02}"] += 1
        for kind, name in zip(("device", "browser", "system"), device(agent), strict=True):
            out.numbers[day, kind, name] += 1
        who = f"{ip} {agent}"
        out.people.add((day, who))
        out.readers.add((day, path, who))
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
