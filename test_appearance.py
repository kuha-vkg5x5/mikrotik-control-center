import pytest

from appearance import LABEL_TO_THEME, THEME_LABELS, normalize_hex
from icons import ICON_NAMES
from nav_tabs import selected_bg
from ui_theme import is_valid_hex


@pytest.mark.parametrize("raw,exp", [("#e8478b", "#E8478B"), (" E8478B ", "#E8478B"), ("#E8478B", "#E8478B"),
                                     ("", None), (None, None), ("#12345", None), ("zzzzzz", None), ("#E8478B00", None)])
def test_normalize_hex(raw, exp):
    assert normalize_hex(raw) == exp


def test_theme_labels_roundtrip():
    assert set(THEME_LABELS) == {"Light", "Dark", "System"}
    assert all(LABEL_TO_THEME[label] == key for key, label in THEME_LABELS.items())
    assert THEME_LABELS["Light"] == "День" and THEME_LABELS["Dark"] == "Ніч"


def test_icons_cover_all_navigation_pages():
    for name in ("monitor", "devices", "topology", "vpn", "firewall", "deploy", "rules", "backup"):
        assert name in ICON_NAMES


def test_selected_bg_depends_on_theme_and_accent():
    day, night = selected_bg("light", "#6C5CE7"), selected_bg("dark", "#6C5CE7")
    assert is_valid_hex(day) and is_valid_hex(night) and day != night
    assert selected_bg("light", "#6C5CE7") != selected_bg("light", "#E8478B")
