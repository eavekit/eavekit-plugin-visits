"""后端的文字：T("键", 参数=值)。中英文在 locales/ 里，键和参数要一样，检查工具会核对。"""

from eavekit import i18n

T = i18n.of(__package__)
