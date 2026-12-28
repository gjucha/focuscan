"""Every user-facing text has an English version."""
import ast
import re
from pathlib import Path

import pytest

from focuscan import dtc, i18n, modules, obd
from focuscan.i18n import EN, t

SOURCES = [p for p in Path(i18n.__file__).parent.glob("*.py") if p.name not in ("i18n.py", "dtc.py")]
POLISH = re.compile("[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]")


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.name)
def test_all_texts_translated(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = {id(n.value) for n in ast.walk(tree)
                  if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)}
    missing = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and getattr(node.func, "id", "") == "t"
                and isinstance(node.args[0], ast.Constant) and node.args[0].value not in EN):
            missing.add(node.args[0].value)
        if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                and id(node) not in docstrings and POLISH.search(node.value)
                and node.value not in EN):
            missing.add(node.value)
    # Group title shown in both languages.
    missing -= {"Language / Język"}
    assert not missing


def test_tables_translated():
    names = {p.name for p in obd.PIDS.values()} | set(obd._CONTINUOUS) | set(obd._NON_CONTINUOUS)
    names |= {urgency for _, urgency, _ in dtc._TABLE.values()} | {dtc.UNKNOWN}
    names |= {check for _, _, check in dtc._TABLE.values()} | set(dtc._SYSTEMS.values())
    names |= {text for row in dtc._FORD.values() for text in row[2:]}
    names |= set(modules.MODULES.values()) | set(modules.PROBLEMS.values())
    names |= set(obd.STATUS_TEXT.values()) | {dtc.describe("P1ABC").check}
    assert not names - set(EN)
    assert set(dtc._EN) == set(dtc._TABLE)
    assert not set(dtc._FORD) & set(dtc._TABLE)


def test_placeholders_match():
    fields = lambda s: set(re.findall(r"\{(\w+)\}", s))
    assert not [k for k, v in EN.items() if fields(k) != fields(v)]


def test_switching():
    try:
        assert i18n.DEFAULT == "en" and t("Zegary") == "Gauges"
        assert dtc.describe("P0171").text == "Mixture too lean"
        i18n.set_language("pl")
        assert t("Zegary") == "Zegary" and i18n.num(1.5, 1) == "1,5"
        assert dtc.describe("P0171").text == "Mieszanka zbyt uboga"
    finally:
        i18n.set_language("en")
