"""每个插件都要过的，一般不用改。"""

import json
import tomllib
from importlib.metadata import entry_points
from pathlib import Path

from eavekit import Kit, check

from eavekit_visits import Visits

ROOT = Path(__file__).parent.parent


def test_easy_to_maintain(kit):
    assert check.problems(kit) == []


def test_same_version_everywhere():
    here = Visits.version
    assert tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"] == f"{here}+eave"
    assert json.loads((ROOT / "web/package.json").read_text("utf-8"))["version"] == here
    assert f"protocol: '{Visits.protocol}'" in (ROOT / "web/index.js").read_text("utf-8")


def test_can_be_made_without_arguments():
    """以后要能在后台安装，创建时不能要参数。站点非传不可的，删掉这条，并在说明里写清楚。"""
    assert Visits().name == "visits"


def test_can_be_found():
    """后台安装靠安装包里的入口点找到插件类。"""
    here = [e for e in entry_points(group="eavekit.plugins") if e.name == Visits.name]
    assert [e.load() for e in here] == [Visits]


def test_upgrade_twice_and_stop_twice(kit, site):
    kit.prepare()
    kit.check()
    kit.stop()
    kit.start()
    again = Kit(site, [Visits()])
    assert again.pending() == []
