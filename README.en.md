<img src="docs/banner.svg" width="100%" alt="Site Analytics: know how many people came by">

# Site Analytics

[简体中文](README.md) | English

[![Version](https://img.shields.io/github/v/release/eavekit/eavekit-plugin-visits?label=Version)](https://github.com/eavekit/eavekit-plugin-visits/releases/latest)
[![Tests](https://img.shields.io/github/actions/workflow/status/eavekit/eavekit-plugin-visits/check.yml?event=pull_request&label=Tests)](https://github.com/eavekit/eavekit-plugin-visits/actions/workflows/check.yml)
[![Framework](https://img.shields.io/badge/dynamic/regex?url=https%3A%2F%2Fraw.githubusercontent.com%2Feavekit%2Feavekit-plugin-visits%2Fmain%2Fpyproject.toml&search=eavekit%3E%3D%28%5B0-9.%5D%2B%29&replace=%E2%89%A5%20$1&label=Framework&color=blue)](https://github.com/eavekit/eavekit/releases)
[![Python](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Feavekit%2Feavekit-plugin-visits%2Fmain%2Fpyproject.toml&label=Python)](https://www.python.org/downloads/)
[![License](https://img.shields.io/github/license/eavekit/eavekit-plugin-visits?label=License)](LICENSE)

Counts visitors, page views and referrers, without adding a script to your pages.

## What it does

- Shows daily page views and visitors for up to about a year, and can compare them with the previous period.
- Shows top pages, and each page's daily views and visitors.
- Shows referrers, devices, browsers, operating systems and time of day.
- Lists 404 addresses, and tells links on your own site, links from other sites and unknown sources apart.
- Custom addresses let you count downloads, scripts and other files separately.
- Reads your site's access log directly, so visitors' browsers send no extra requests.
- Available in Simplified Chinese and English.

It doesn't show who's online now, time on page, bounce rate, visitors' cities or one visitor's history, and it can't cross-filter devices or time of day with pages or referrers.

### How things are counted

| Item | Rule |
|---|---|
| Page views | Only web pages: the address ends in `/` or `.html` and the status is 200 or 304. Images, styles and 404s aren't counted |
| Visitors | The same address and browser on the same day count as one person. People who share a network and use the same browser count as one, and a phone that changes networks counts as two, so this is an estimate |
| Visitors per page | One person viewing the same page several times in a day counts once. Viewing several pages counts once for each, so the pages add up to more than the total number of visitors |
| Devices, browsers, operating systems, time of day | Counted per view, so they add up to the page views. They're recognized by the name the browser reports, and anything not recognized goes under “Other”. Newer iPads report themselves as Macs by default and count as desktop |
| Comparison with the previous period | Compares with the same number of days just before. Shown only if that period has complete data. Today isn't over yet, so the result is slightly low. To compare the last year with the year before, set “Days to keep data” to more than 730 |
| 404 addresses | Only addresses with status 404 that end in `/` or `.html`, without bots, and not counted as page views. Your own site, other sites and unknown sources each record up to 100 addresses a day. “Website addresses” decides what counts as your own site. If it's empty, everything counts as other sites |
| Custom addresses to count | Counted once for each status 200 or 304, without bots. Shown only as separate numbers and not included elsewhere. Up to 500 addresses a day. When a browser uses its cache, nothing is logged and so nothing is counted |
| Owner mark | Lines that end with the mark are skipped entirely and count towards nothing |
| Bots | Counted separately, by the name the browser reports. Bots that pose as browsers can't be recognized |

The log is read every 5 minutes from where it left off. When the log is rotated, the old file is finished first. The position and the results are saved together, so nothing is counted twice after an interruption.

## Install and turn on

Requires protocol 0.1 and framework 0.1.32. Supports SQLite, PostgreSQL, MySQL and MariaDB. Creating the plugin takes no arguments.

```python
kit = Kit(Site(), [Visits()])
```

1. Fill in “Access log” (`visits_log`). Counting starts once it's filled in.
2. Make sure your site's program can read that file and its folder. Read-only is enough.
3. Make sure the log is in nginx's `combined` format. Extra columns at the end of the line are fine.

The first time, it reads the current access log from the start. It doesn't read older, compressed logs.

To stop using it, remove the plugin from the list and restart.

### Show the page

On a site with Plugin Manager, install it from the admin panel and it's ready to use. To add it yourself:

```js
import visits from 'eavekit-visits-web/page.js'
```

Put `visits(host)` in the `plugins` of `createKit`. To show pages by title instead of address, pass in `title(address)`: `visits(host, { title })`, or `createPage(host, { title })` if you place the page on its own.

“Visits in the last 7 days” can go on the home page, in the sidebar or in a dialog. Choose the place in your site.

### Leave out the owner's own visits

1. On your web server, add a column to the end of each log line: a fixed value when the owner visits, and `-` for everyone else. How to recognize the owner is up to your web server.
2. Enter that value in “Owner mark”. It can't contain spaces or quotation marks. It doesn't matter whether the log puts it in quotation marks.

Logs without this column can still be read as usual.

### Custom addresses to count

Write them as `address=name`, separated by commas, for example:

```
/assets/play-*.js=Game *, /files/*.zip=Downloads
```

- An address starts with `/` and leaves out the question mark and anything after it. `*` stands for a piece of text without `/`. Up to three in each rule.
- `*` in the name is replaced by the matching text from the address. If the name has no `*`, all matching addresses are counted together. Without a name, the address is shown.
- If an address matches several rules, the first one applies.
- Addresses are what's stored, so changing a name updates past data too. If you delete a rule, its numbers are no longer shown, and they come back when you add it again.
- A new rule counts from the next time the log is read. Earlier visits aren't added.

## Dependencies

No other plugin is required.

- Optional: if the site provides `vault`, visitor marks include the site's key, so nobody can work out visitors' addresses from the database alone. We recommend installing the Safeguards plugin.
- Backups: since 0.2.2, the Backup plugin skips the two temporary tables `visits_seen` and `visits_salt`. If you back up PostgreSQL another way, add `pg_dump --no-unlogged-table-data`.
- For other plugins: if the log can't be read, it reports that in `monitor.checks`.

## Settings

| Key | Name | Default | Description |
|---|---|---|---|
| `visits_log` | Access log | Empty | Your site's access log in nginx `combined` format. Nothing is read if it's empty |
| `visits_sites` | Website addresses | Empty | Separate them with commas. Visits coming from these addresses aren't counted as referrers. Links on the page use the first one |
| `visits_hours` | Time zone | 8 | Offset from UTC in hours. Decides where each day starts. -12 to 14 |
| `visits_days` | Days to keep data | 365 | In days, 1 to 3650 |
| `visits_extra` | Custom addresses to count | Empty | Written as `address=name`, separated by commas. See [Custom addresses to count](#custom-addresses-to-count) |
| `visits_owner` | Owner mark | Empty | Lines whose last column equals this value aren't counted. See [Leave out the owner's own visits](#leave-out-the-owners-own-visits). Not used if it's empty or `-` |

## Permissions

| Key | What it allows | Suggested for |
|---|---|---|
| `visits:read` | View site analytics | Administrators |

## API

| Route | Who can call it | What it does |
|---|---|---|
| `GET /visits` | `visits:read` | Returns statistics for the last few days. Some of the fields are listed below. `days` is the number of days, 1 to 400, 30 by default |
| `GET /visits/pages` | `visits:read` | Lists more top pages, 50 at a time. `skip` is how many to skip, 30 by default. `more` in the result says whether there are more |
| `GET /visits/page` | `visits:read` | Returns one page's daily views and visitors. `path` is the page's address. Version 0.1.11 and earlier didn't count visitors, so those values are empty |

Some of the fields that `GET /visits` returns:

- `on`: whether the access log is filled in.
- `site`: the first of the website addresses.
- `since`: the first day with data, empty if there's none.
- `was`: the previous period's totals, empty if its data is incomplete.
- `devices`, `browsers`, `systems`, `hours`: devices, browsers, operating systems and time of day.
- `finer`: the day devices and time of day started being counted, empty if there's data for the whole period.
- `lost`: 404 addresses.
- `extras`: custom addresses.
- `odd`: rules for custom addresses that couldn't be understood.

## Tables

| Table | What it stores | Personal data |
|---|---|---|
| `visits_count` | Daily page views and visitors, views and visitors of each page, and counts for each referrer, device, browser, operating system, hour, 404 address and custom address | No. Referrers are stored only as domain names, and the items aren't linked to each other |
| `visits_seen` | Temporary table with today's and yesterday's visitor marks, used to count each visitor once | Marks are calculated from a random value for the day, the site's key, the visitor's address and the browser, plus the page's address for visitors per page. A mark alone can't identify a person. Deleted within three days and not backed up |
| `visits_salt` | Temporary table with today's and yesterday's random values | No. Deleted together with the marks, which can't be traced back after that |
| `visits_mark` | Position in the log | No |

Visitors' addresses aren't written to the database. The access log itself contains them, and your site decides how long to keep it.

## Disable and remove

The tables are kept after you disable the plugin. When you install it again, it continues from where it left off. If that log has been compressed in the meantime, it reads the current log from the start.

If you no longer need it, back up first, then drop the four tables above.

## Upgrade notes

For what changed in each version, how to upgrade and whether you can roll back, see [CHANGELOG.md](CHANGELOG.md) (Chinese).

## Development

```bash
pip install vendor/*.whl
pip install --find-links vendor -e '.[dev]'
pytest && (cd web && node --test)
```

Testing on PostgreSQL, MySQL or MariaDB wipes the target database, so point it only at an empty one kept for testing:

```bash
EAVEKIT_TEST_DB=postgresql+psycopg://user:password@127.0.0.1/empty pytest
```

[Testing](https://github.com/eavekit/eavekit/blob/main/docs/en/test-a-plugin.md) · [Releasing](https://github.com/eavekit/eavekit/blob/main/docs/release.md) (Chinese)

## License

[Apache-2.0](LICENSE)
