import customtkinter as ctk
import pytest

from nav_tabs import NavTabs
from settings import _clean


@pytest.fixture
def tabs():
    root = ctk.CTk()
    nav = NavTabs(root)
    for name in ("A", "B", "C", "D"):
        nav.add(name, name, "monitor")
    yield nav
    root.destroy()


def test_move_changes_order(tabs):
    assert tabs.move("D", 0) and tabs.order() == ["D", "A", "B", "C"]
    assert tabs.move("D", 99) and tabs.order() == ["A", "B", "C", "D"]
    assert not tabs.move("A", 0) and not tabs.move("X", 1)


def test_apply_order_ignores_unknown_and_keeps_new(tabs):
    tabs.apply_order(["C", "Z", "A"])
    assert tabs.order() == ["C", "A", "B", "D"]


def test_drop_callback_reports_order(tabs):
    seen = []
    tabs.on_reorder = seen.append
    tabs._drop(tabs._items["A"])
    assert seen == [["A", "B", "C", "D"]]


def test_settings_tab_order_cleaned():
    assert _clean({"tab_order": ["A", 5, "B"]})["tab_order"] == ["A", "B"]
    assert _clean({"tab_order": "oops"})["tab_order"] == []
