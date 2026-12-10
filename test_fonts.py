import customtkinter as ctk

import fonts
from fonts import DEFAULT_SIZE, SIZE_BONUS, UI_FONT, apply_default_font, mono_font, ui_font


def test_ui_font_tuple():
    assert ui_font(12) == (UI_FONT, 12 + SIZE_BONUS)
    assert ui_font(12, "bold") == (UI_FONT, 12 + SIZE_BONUS, "bold")
    assert ui_font("10")[1] == 10 + SIZE_BONUS


def test_default_font_is_times_new_roman():
    assert UI_FONT == "Times New Roman"


def test_mono_font_kept_for_tables():
    assert mono_font(11) == ("Consolas", 11)


def test_apply_default_font_changes_theme():
    apply_default_font()
    cfg = ctk.ThemeManager.theme["CTkFont"]
    assert cfg["family"] == UI_FONT and cfg["size"] == DEFAULT_SIZE + SIZE_BONUS


def test_apply_default_font_is_idempotent():
    assert apply_default_font() == apply_default_font()


def test_no_hardcoded_segoe_left_in_code():
    import glob
    for path in glob.glob("*.py"):
        if path.startswith("test_") or path == "fonts.py":
            continue
        assert "Segoe UI" not in open(path, encoding="utf-8").read(), path
