from sqlalchemy import BigInteger, Column, Integer, MetaData, String, Table

meta = MetaData()
# 每天的数。kind：all 总次数，people 多少人，page 每一页，from 从哪个网站来，bot 爬虫
count = Table(
    "visits_count", meta,
    Column("day", String(10), primary_key=True), Column("kind", String(10), primary_key=True), Column("name", String(300), primary_key=True),
    Column("number", Integer, nullable=False),
)
# 今天和昨天谁来过，只用来不重复地数人。存的是当天才有效的指纹，过后就删
seen = Table("visits_seen", meta, Column("day", String(10), primary_key=True), Column("tag", String(64), primary_key=True))
# 日志读到哪了
mark = Table("visits_mark", meta, Column("path", String(500), primary_key=True), Column("file", String(40), nullable=False), Column("place", BigInteger, nullable=False))
