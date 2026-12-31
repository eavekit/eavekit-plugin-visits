"""访问统计。读网站自己的访问日志，不往网页里放脚本。认日志在 reader.py，表在 store.py，做事的函数在 service.py。"""

import logging
from pathlib import Path

from eavekit import Migration, Permission, Plugin, Setting, Task
from fastapi import APIRouter, Query

from . import reader, service, store

log = logging.getLogger("eavekit.visits")


class Visits(Plugin):
    name = "visits"
    title = "访问统计"
    tags = ("网站", "统计")
    protocol = "0.1"
    version = "0.1.13"
    project = "eavekit/eavekit-plugin-visits"
    metadata = store.meta
    migrations = (Migration("keep_out_of_backups", store.keep_out_of_backups, new_site=True),)
    permissions = (Permission("visits:read", "查看访问统计", "访问统计"),)
    settings = (
        Setting("visits_log", "访问日志", "", "网站访问日志，nginx combined 格式。留空则不读取"),
        Setting("visits_sites", "网站地址", "", "多个用逗号分隔。来自这些网址的访问不计入来源"),
        Setting("visits_hours", "时区", 8, "与 UTC 的时差（小时），用于划分每天的统计", unit="小时", least=-12, most=14),
        Setting("visits_days", "数据保留天数", 365, unit="天", least=1, most=3650),
        Setting("visits_extra", "自定义统计地址", "", "写成“地址=名称”，多个用逗号分隔，地址中可用 * 代替一段文字，例如 /files/*.zip=下载 *。命中的按次数单独列出，不计入浏览量"),
        Setting("visits_owner", "站长标记", "", "日志每行最后一栏等于此值时不计入统计，需先在网站服务器上配置。留空则不使用"),
    )
    tasks = (Task("读取访问日志", "follow", 5), Task("清理旧的统计", "sweep", 720))
    slots = {"monitor.checks": "checks"}

    def setup(self, kit):
        self.kit, self.wrong = kit, ""

    def follow(self, db):
        """每次最多读十批。读不完下一轮接着读，不会一直占着。"""
        host = self.kit.host
        path, self.wrong = host.setting("visits_log"), ""
        if not path:
            return
        mine = {s.strip().split("//")[-1].split("/")[0].split(":")[0].removeprefix("www.") for s in host.setting("visits_sites").replace("，", ",").split(",")} - {""}

        vault = self.kit.service("vault")
        mix = (lambda text: vault.tag("visits", text)) if vault else service.plain  # 站点的密钥不在数据库里，光拿到库也试不出是谁

        extra, _ = reader.rules(host.setting("visits_extra"))
        owner = self.owner()

        try:
            for _ in range(10):
                more = service.follow(db, Path(path), host.setting("visits_hours"), mine, mix, extra, owner)
                db.commit()
                if not more:
                    break
        except OSError as e:
            db.rollback()
            self.wrong = f"无法读取网站访问日志：{type(e).__name__}"
            log.warning("%s", self.wrong)

    def owner(self) -> str:
        """nginx 里没有值的那一栏写成 -，填它等于谁都不数，当没填。"""
        told = self.kit.host.setting("visits_owner").strip().strip('"')
        return "" if told == "-" else told

    def sweep(self, db):
        host = self.kit.host
        service.sweep(db, service.today(host.setting("visits_hours")), max(host.setting("visits_days"), 1))
        db.commit()

    def checks(self, db):
        return {"visits log": self.wrong} if self.wrong else {}

    def routers(self):
        host = self.kit.host
        api = APIRouter(prefix="/visits")

        def today() -> str:
            return service.today(host.setting("visits_hours"))

        @api.get("")
        def look(days: int = Query(30, ge=1, le=400), me=host.user("visits:read"), db=host.db()):
            """最近几天每天多少次、多少人，和前面同样长的一段比，看得最多的页面，从哪来、用什么看、几点看，404 地址和自定义统计地址"""
            extra, odd = reader.rules(host.setting("visits_extra"))
            here = {"on": bool(host.setting("visits_log")), "site": service.home(host.setting("visits_sites")), "odd": odd}
            return here | service.look(db, today(), days, extra)

        @api.get("/pages")
        def pages(days: int = Query(30, ge=1, le=400), skip: int = Query(30, ge=0, le=1_000_000), me=host.user("visits:read"), db=host.db()):
            """看得最多的页面，接着往后列"""
            return service.pages(db, today(), days, skip)

        @api.get("/page")
        def page(path: str = Query(max_length=300), days: int = Query(30, ge=1, le=400), me=host.user("visits:read"), db=host.db()):
            """一个网页每天多少次、多少人"""
            return {"days": service.page(db, today(), days, path)}

        return [api]
