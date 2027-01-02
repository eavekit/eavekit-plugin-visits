<img src="docs/banner.svg" width="100%" alt="访问统计：来过多少人，心里有数">

# 访问统计

简体中文 | [English](README.en.md)

[![版本](https://img.shields.io/github/v/release/eavekit/eavekit-plugin-visits?label=%E7%89%88%E6%9C%AC)](https://github.com/eavekit/eavekit-plugin-visits/releases/latest)
[![测试](https://img.shields.io/github/actions/workflow/status/eavekit/eavekit-plugin-visits/check.yml?event=pull_request&label=%E6%B5%8B%E8%AF%95)](https://github.com/eavekit/eavekit-plugin-visits/actions/workflows/check.yml)
[![框架](https://img.shields.io/badge/dynamic/regex?url=https%3A%2F%2Fraw.githubusercontent.com%2Feavekit%2Feavekit-plugin-visits%2Fmain%2Fpyproject.toml&search=eavekit%3E%3D%28%5B0-9.%5D%2B%29&replace=%E2%89%A5%20%241&label=%E6%A1%86%E6%9E%B6&color=blue)](https://github.com/eavekit/eavekit/releases)
[![Python](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Feavekit%2Feavekit-plugin-visits%2Fmain%2Fpyproject.toml&label=Python)](https://www.python.org/downloads/)
[![许可证](https://img.shields.io/github/license/eavekit/eavekit-plugin-visits?label=%E8%AE%B8%E5%8F%AF%E8%AF%81)](LICENSE)

统计访客数、页面浏览量和访问来源，无需在网页中加入脚本。

## 做什么

- 查看每日浏览量和访客数，最长近 1 年，可与上一时段对比。
- 查看热门页面，以及每个页面每天的浏览量和访客数。
- 查看访问来源、设备类型、浏览器、操作系统和时段分布。
- 列出 404 地址，区分本站、外站和来源不明。
- 自定义统计地址，单独统计下载、脚本等文件的访问次数。
- 直接读取网站的访问日志，访客的浏览器不会多发请求。
- 界面支持简体中文和英文。

不支持：实时在线、停留时间、跳出率、访客所在城市、单个访客的浏览记录，以及设备、时段与页面、来源之间的交叉筛选。

### 统计规则

| 项目 | 规则 |
|---|---|
| 浏览量 | 只计网页：地址以 `/` 或 `.html` 结尾，状态为 200 或 304。图片、样式和 404 不计入 |
| 访客数 | 同一天内地址和浏览器都相同的计为一人。多人共用网络且浏览器相同时计为一人，手机切换网络后计为两人，因此是近似值 |
| 页面访客数 | 同一人当天多次查看同一页面只计一次，查看多个页面则每页各计一次，因此各页之和会大于总访客数 |
| 设备、浏览器、操作系统、时段 | 按次数统计，合计等于浏览量。根据浏览器上报的名称识别，无法识别的归入“其他”。较新的 iPad 默认上报为 Mac，会计为电脑 |
| 与上一时段对比 | 与紧邻的相同天数对比，上一时段数据完整时才显示。今天尚未结束，结果会略微偏低。查看近 1 年并与前一年对比时，“数据保留天数”需设为 730 天以上 |
| 404 地址 | 只记录状态为 404、以 `/` 或 `.html` 结尾的地址，不含爬虫，不计入浏览量。本站、外站和来源不明每天各最多记录 100 个地址，超出的不记录。本站由“网站地址”决定，留空则都计为外站 |
| 自定义统计地址 | 状态为 200 或 304 时计一次，不含爬虫，只单独列出次数，不计入其他统计。每天最多记录 500 个地址。浏览器直接使用缓存时日志中没有记录，无法统计 |
| 站长标记 | 日志行尾带有标记的整行跳过，不计入任何统计 |
| 爬虫 | 单独统计，根据浏览器上报的名称识别，伪装成浏览器的无法识别 |

日志每 5 分钟从上次的位置继续读取。日志轮换时先读完旧文件。读取位置和统计结果一起保存，中断后不会重复计数。

## 安装和开关

需要协议 0.1、框架 0.1.32，支持 SQLite、PostgreSQL、MySQL 和 MariaDB，创建插件时无需参数。

```python
kit = Kit(Site(), [Visits()])
```

1. 填写“访问日志”（`visits_log`），填写后开始统计。
2. 确认站点程序对该文件及其所在文件夹有读取权限，只读即可。
3. 确认日志为 nginx 的 `combined` 格式，行尾可以有额外的栏。

首次读取会从头读取当前访问日志，不读取更早的压缩日志。

停用：从清单中移除插件，然后重启。

### 显示页面

安装了插件管理的站点，在后台安装后即可使用。自行接入时：

```js
import visits from 'eavekit-visits-web/page.js'
```

将 `visits(host)` 放进 `createKit` 的 `plugins`。需要把网页地址显示为标题时，传入 `title(地址)`：`visits(host, { title })`，或单独放置页面时使用 `createPage(host, { title })`。

“近 7 天访问”可放在首页、侧边栏和弹窗，位置在站点中调整。

### 排除站长自己的访问

1. 在网站服务器上为日志每行末尾添加一栏：站长访问时写入固定值，其他访问写 `-`。如何识别站长由网站服务器决定。
2. 将该固定值填入“站长标记”。值中不能有空格和引号，日志中是否用引号括起均可。

没有这一栏的日志仍可正常读取。

### 自定义统计地址

写成 `地址=名称`，多个用逗号分隔，例如：

```
/assets/play-*.js=小游戏 *, /files/*.zip=下载
```

- 地址以 `/` 开头，不含问号及其后的内容。`*` 代替一段不含 `/` 的文字，每条最多三个。
- 名称中的 `*` 替换为地址中对应的文字。名称不含 `*` 时，匹配的地址合并为一项。不写名称时显示地址。
- 一个地址匹配多条规则时，以最前面的一条为准。
- 保存的是地址，修改名称后历史数据同步更新。删除规则后不再显示，重新添加后恢复。
- 新规则从下一次读取日志开始统计，不补算之前的访问。

## 依赖

没有必须安装的插件。

- 可选：站点提供 `vault` 时，访客标记会加入站点密钥，仅凭数据库无法试出访客地址。建议安装安全防护插件。
- 备份：备份插件 0.2.2 起跳过 `visits_seen` 和 `visits_salt` 两张临时表。使用其他方式备份 PostgreSQL 时，添加参数 `pg_dump --no-unlogged-table-data`。
- 提供给其他插件：无法读取日志时，在 `monitor.checks` 中报告。

## 设置

| 键 | 名称 | 默认 | 说明 |
|---|---|---|---|
| `visits_log` | 访问日志 | 空 | 网站访问日志，nginx `combined` 格式。留空则不读取 |
| `visits_sites` | 网站地址 | 空 | 多个用逗号分隔。来自这些网址的访问不计入来源，页面中的链接使用第一个 |
| `visits_hours` | 时区 | 8 | 与 UTC 的时差（小时），用于划分每天的统计，-12 到 14 |
| `visits_days` | 数据保留天数 | 365 | 单位为天，1 到 3650 |
| `visits_extra` | 自定义统计地址 | 空 | 写成 `地址=名称`，多个用逗号分隔，见[自定义统计地址](#自定义统计地址) |
| `visits_owner` | 站长标记 | 空 | 日志每行最后一栏等于此值时不计入统计，见[排除站长自己的访问](#排除站长自己的访问)。留空或填 `-` 则不使用 |

## 权限

| 键 | 能做什么 | 建议给谁 |
|---|---|---|
| `visits:read` | 查看访问统计 | 管理员 |

## 接口

| 接口 | 谁能调 | 做什么 |
|---|---|---|
| `GET /visits` | `visits:read` | 返回最近几天的统计，部分字段见下方。`days` 为天数，1 到 400，默认 30 |
| `GET /visits/pages` | `visits:read` | 继续列出热门页面，每次 50 个。`skip` 为跳过的数量，默认 30；返回的 `more` 表示后面是否还有 |
| `GET /visits/page` | `visits:read` | 返回单个页面每天的浏览量和访客数，`path` 为页面地址。0.1.11 及更早版本未统计访客数，对应的值为空 |

`GET /visits` 返回的部分字段：

- `on`：是否已填写访问日志。
- `site`：网站地址中的第一个。
- `since`：从哪天开始有数据，没有数据时为空。
- `was`：上一时段的总数，数据不完整时为空。
- `devices`、`browsers`、`systems`、`hours`：设备类型、浏览器、操作系统和时段分布。
- `finer`：设备和时段从哪天开始统计，整个时段都有数据时为空。
- `lost`：404 地址。
- `extras`：自定义统计地址。
- `odd`：无法识别的自定义统计地址规则。

## 数据表

| 表 | 存什么 | 有没有个人信息 |
|---|---|---|
| `visits_count` | 每日浏览量和访客数，每个页面的浏览量和访客数，各来源、设备、浏览器、操作系统、时段、404 地址和自定义统计地址的次数 | 没有。来源只记录域名，各项之间不关联 |
| `visits_seen` | 临时表，今天和昨天的访客标记，用于访客数去重 | 标记由当天随机值、站点密钥、访客地址和浏览器计算得出，统计页面访客数时还加入网页地址。仅凭标记无法识别同一个人，三天内删除，不进入备份 |
| `visits_salt` | 临时表，今天和昨天的随机值 | 没有。与标记一起删除，删除后标记无法还原 |
| `visits_mark` | 日志读取位置 | 没有 |

访客地址不写入数据库。访问日志本身包含访客地址，保留时间由网站决定。

## 停用和移除

停用后数据表保留。重新安装后从上次的位置继续读取；如果该日志已被压缩，则从当前日志的开头读取。

不再使用时，先备份，再删除上面四张表。

## 升级记录

### 0.1.13

各版本的更新内容、升级方法和能否回退，见 [CHANGELOG.md](CHANGELOG.md)。

## 开发

```bash
pip install vendor/*.whl
pip install --find-links vendor -e '.[dev]'
pytest && (cd web && node --test)
```

使用 PostgreSQL、MySQL 或 MariaDB 测试时，会清空目标数据库，只能指向专用的空库：

```bash
EAVEKIT_TEST_DB=postgresql+psycopg://用户:密码@127.0.0.1/空库 pytest
```

[测试方法](https://github.com/eavekit/eavekit/blob/main/docs/test-a-plugin.md) · [发版方法](https://github.com/eavekit/eavekit/blob/main/docs/release.md)

## 许可证

[Apache-2.0](LICENSE)
