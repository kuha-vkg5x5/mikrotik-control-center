import pytest

from ui_theme import ACCENT_COLORS, BAD, GOOD, delta_info, format_count, palette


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


@pytest.mark.parametrize("v,exp", [(0, "0"), (999, "999"), (1234567, "1 234 567"), (12345678, "12.3M"), (None, "-"), ("x", "-"), (-5, "-5")])
def test_format_count(v, exp):
    assert format_count(v) == exp


from ui_theme import (CUSTOM_ACCENT, DEFAULT_CUSTOM, VIOLET, accent_pair, darken, get_accent, gradient_for,
                      hex_to_rgb, is_valid_hex, lighten, luminance, mix, rgb_to_hex, set_accent, shift_hue)


@pytest.mark.parametrize("v,ok", [("#AABBCC", True), ("#aabbcc", True), ("AABBCC", False), ("#ABC", False),
                                  ("#GGHHII", False), ("", False), (None, False), (123, False)])
def test_is_valid_hex(v, ok):
    assert is_valid_hex(v) is ok


def test_rgb_roundtrip_and_clamp():
    assert hex_to_rgb("#0A0B0C") == (10, 11, 12)
    assert rgb_to_hex((10, 11, 12)) == "#0A0B0C"
    assert rgb_to_hex((-5, 300, 12.4)) == "#00FF0C"


def test_mix_lighten_darken():
    assert mix("#000000", "#FFFFFF", 0.5) == "#808080"
    assert lighten("#000000", 1) == "#FFFFFF" and darken("#FFFFFF", 1) == "#000000"
    assert lighten("#336699", 0) == "#336699"


def test_shift_hue_keeps_valid_color_and_wraps():
    assert is_valid_hex(shift_hue("#6C5CE7", 28)) and is_valid_hex(shift_hue("#6C5CE7", -400))
    assert shift_hue("#FF0000", 360) == "#FF0000"
    assert shift_hue("#808080", 90) == "#808080"          # сірий не має відтінку


def test_gradient_for_light_color_is_darkened():
    c1, c2 = gradient_for("#FFFF00")
    assert luminance(c1) < 0.62 and is_valid_hex(c2)
    assert gradient_for("#6C5CE7")[0] == "#6C5CE7"


def test_accent_pair_presets_custom_and_fallbacks():
    assert accent_pair("Violet")[0] == VIOLET
    assert accent_pair(CUSTOM_ACCENT, "#112233")[0] == "#112233"
    assert accent_pair(CUSTOM_ACCENT, "oops")[0] == DEFAULT_CUSTOM.upper()
    assert accent_pair("Nope")[0] == VIOLET
    base, hover = accent_pair("Pink")
    assert luminance(hover) < luminance(base)


def test_accent_state():
    old = get_accent()
    set_accent("#123456")
    assert get_accent() == "#123456"
    set_accent("garbage")
    assert get_accent() == "#123456"
    set_accent(old)
