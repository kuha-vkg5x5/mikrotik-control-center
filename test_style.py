import copy

import pytest

import ui_theme as ut
from settings import _clean
from ui_apply import _map_color


@pytest.fixture(autouse=True)
def restore_palettes():
    ut.apply_background("dark", None)                  # незалежно від збережених налаштувань на цьому комп'ютері
    ut.apply_background("light", None)
    saved = copy.deepcopy((ut.DARK, ut.LIGHT))
    yield
    ut.DARK.update(saved[0])
    ut.LIGHT.update(saved[1])


def test_default_look_is_green():
    assert "Orange" in ut.ACCENT_PRESETS and list(ut.ACCENT_PRESETS)[0] == "Green"
    assert _clean({})["accent"] == "Green" and _clean({})["ui_style"] == 1        # старий файл без ключа = стиль 1
    assert _clean({"ui_style": 3})["ui_style"] == 3


def test_on_color_picks_readable_text():
    assert ut.on_color("#2BDC95") != "#FFFFFF" and ut.on_color("#0B3D2A") == "#FFFFFF"


def test_palettes_have_same_keys():
    assert set(ut.DARK) == set(ut.LIGHT) == set(ut.BASE_PALETTES["dark"])


@pytest.mark.parametrize("bg,dark", [("#E8F0FF", False), ("#1B2430", True), ("#000000", True), ("#FFFFFF", False)])
def test_derive_palette_is_complete_and_valid(bg, dark):
    pal = ut.derive_palette(bg, dark)
    assert set(pal) == set(ut.DARK) and all(ut.is_valid_hex(v) for v in pal.values())
    assert pal["bg"] == bg
    # текст контрастний до фону
    assert (ut.luminance(pal["text"]) > ut.luminance(pal["bg"])) == dark


def test_apply_background_changes_and_resets_in_place():
    old_bg = ut.LIGHT["bg"]
    mapping = ut.apply_background("light", "#E8F0FF")
    assert ut.LIGHT["bg"] == "#E8F0FF" and mapping[old_bg.upper()] == "#E8F0FF"
    assert ut.DARK == ut.BASE_PALETTES["dark"], (ut.DARK, ut.BASE_PALETTES["dark"])
    back = ut.apply_background("light", None)
    assert ut.LIGHT == ut.BASE_PALETTES["light"] and back["#E8F0FF"] == old_bg
    assert ut.apply_background("light", "не колір") == {}                         # некоректний колір = стандартна палітра


def test_settings_background_validated():
    s = _clean({"bg_dark": "#1b2430", "bg_light": "red"})
    assert s["bg_dark"] == "#1B2430" and s["bg_light"] == ""


def test_map_color_handles_strings_and_pairs():
    mapping = {"#FFFFFF": "#EEEEEE"}
    assert _map_color("#ffffff", mapping) == "#EEEEEE"
    assert _map_color(("#FFFFFF", "#000000"), mapping) == ("#EEEEEE", "#000000")
    assert _map_color(("#111111", "#000000"), mapping) is None
    assert _map_color("transparent", mapping) is None and _map_color(None, mapping) is None


def test_glass_transparency_moves_fill_towards_background():
    old = dict(ut.GLASS)
    try:
        ut.set_glass("tabs", 0)
        solid = ut.glass_fill("tabs", "dark")
        ut.set_glass("tabs", 90)
        clear = ut.glass_fill("tabs", "dark")
        under = ut.palette("dark")["surface"]
        assert abs(ut.luminance(clear) - ut.luminance(under)) < abs(ut.luminance(solid) - ut.luminance(under))
        ut.set_glass("tabs", 500)
        assert ut.get_glass("tabs") == 90
        ut.set_glass("tabs", "x")
        assert ut.get_glass("tabs") == 90
    finally:
        ut.GLASS.update(old)


def test_glass_button_style_has_day_and_night_colors():
    style = ut.glass_button_style()
    assert len(style["fg_color"]) == 2 and style["border_width"] == 1
    assert ut.glass_button_style(danger=True)["text_color"] != style["text_color"]


def test_glass_settings_are_clamped():
    assert _clean({})["glass_buttons"] == 60 and _clean({"glass_tabs": 200})["glass_tabs"] == 90
    assert _clean({"glass_tabs": "x"})["glass_tabs"] == 60 and _clean({"glass_buttons": -5})["glass_buttons"] == 0


def test_polling_constants_are_fast():
    import app_gui
    assert app_gui.FullMikroTikApp.INET_FAST_PAUSE <= 3
    assert app_gui.FullMikroTikApp.INET_OK_PAUSE <= 6
