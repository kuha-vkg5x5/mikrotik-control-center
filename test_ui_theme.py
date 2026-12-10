import pytest

from ui_theme import ACCENT_COLORS, BAD, GOOD, delta_info, palette


def test_delta_up_is_good():
    assert delta_info(50, 52) == ("↑", "4%", GOOD)


def test_delta_down_is_bad():
    assert delta_info(100, 90) == ("↓", "10%", BAD)


def test_delta_reversed_meaning():
    assert delta_info(50, 60, good_when_up=False)[2] == BAD
    assert delta_info(50, 40, good_when_up=False)[2] == GOOD


@pytest.mark.parametrize("prev,cur", [(None, 5), (0, 5), ("abc", 5), (5, None), (5, 5), (200, 200.4)])
def test_delta_no_arrow(prev, cur):
    assert delta_info(prev, cur) == ("", "", None)


def test_delta_nan():
    assert delta_info(float("nan"), 3)[0] == ""


def test_palette_modes():
    assert palette("light")["bg"] != palette("dark")["bg"]
    assert palette("system") == palette("dark")
    assert palette("LIGHT") == palette("light")


def test_accents_have_hover_pairs():
    assert "Violet" in ACCENT_COLORS
    assert all(len(v) == 2 for v in ACCENT_COLORS.values())
