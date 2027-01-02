from eavekit import sql
from sqlalchemy import BigInteger, Column, Integer, MetaData, String, Table, delete, text

meta = MetaData()
# 每天的数。kind：all 总次数，people 多少人，page 每一页，reader 每一页多少人，from 从哪个网站来，bot 爬虫，
# device、browser、system 用什么看，hour 几点，lost、lost_in、lost_out 404 地址（没写从哪来、从自己网站、从别的网站），extra 自定义统计地址
count = Table(
    "visits_count", meta,
    Column("day", String(10), primary_key=True), Column("kind", String(10), primary_key=True), Column("name", String(300), primary_key=True),
    Column("number", Integer, nullable=False),
)
# 今天和昨天谁来过、看过哪页，只用来不重复地数人。存的是当天的标记，过后就删
seen = Table("visits_seen", meta, Column("day", String(10), primary_key=True), Column("tag", String(64), primary_key=True))
# 每天一个随机值，标记靠它算。和当天的标记一起删，删了以后谁也算不回去
salt = Table("visits_salt", meta, Column("day", String(10), primary_key=True), Column("value", String(64), nullable=False))
# 日志读到哪了
mark = Table("visits_mark", meta, Column("path", String(500), primary_key=True), Column("file", String(40), nullable=False), Column("place", BigInteger, nullable=False))


def keep_out_of_backups(db) -> None:
    """标记和随机值不进备份：PostgreSQL 里改成不记日志的表，MySQL、MariaDB 里写在表的说明上，备份插件会跳过这种表的内容。PostgreSQL异常重启时它们会清空，只是当天的人数多算一些。

    以前的标记不是用随机值算的，一起清掉。"""
    db.execute(delete(seen))
    if db.get_bind().dialect.name == "postgresql":
        for table in (seen, salt):
            db.execute(text(f"ALTER TABLE {table.name} SET UNLOGGED"))
    elif sql.is_mysql(db):
        for table in (seen, salt):
            db.execute(text(f"ALTER TABLE {table.name} COMMENT = '不进备份'"))  # i18n: 备份插件认这几个字
