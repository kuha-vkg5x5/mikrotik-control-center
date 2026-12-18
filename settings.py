"""Збереження налаштувань програми між запусками (файл settings.json).

Пароль до роутера сюди НІКОЛИ не записується.
"""
import json
import os

from app_paths import data_path
import layout_prefs as lp

SETTINGS_FILE = data_path("settings.json")

DEFAULTS = {
    "host": "192.168.50.1",
    "username": "admin",
    "api_port": 8728,                  # порт API роутера (8729 — API з SSL)
    "use_ssl": False,
    "winbox_path": "",                 # де лежить winbox.exe (знаходимо автоматично або питаємо один раз)
    "theme": "Dark",
    "accent": "Green",
    "wan_names": "WAN, ether1, pppoe-out1",
    "custom_accent": "#8E44AD",
    "bg_dark": "",                     # власний колір фону для теми «Ніч» (порожньо = стандартний)
    "bg_light": "",                    # те саме для теми «День»
    "ui_style": 3,                     # 3 = зелений «скляний» стиль; у старих файлах немає -> 1
    "log_height": lp.LOG_DEFAULT,      # висота нижньої панелі логів, px
    "table_font": lp.FONT_DEFAULT,     # розмір шрифту таблиць і логів
    "window": "",                      # останні розмір і позиція вікна ('1280x760+10+20')
    "maximized": False,
    "dialog_sizes": {},                # запам'ятані розміри діалогів
    "glass_buttons": 60,               # прозорість кнопок, % (0–90)
    "glass_tabs": 60,                  # прозорість вкладок і карток, % (0–90)
    "tab_order": [],                   # порядок вкладок у лівому меню (назви), порожньо = стандартний
}

THEMES = ("Dark", "Light", "System")
ACCENTS = ("Orange", "Violet", "Blue", "Teal", "Green", "MikroTik Orange", "Pink", "Custom")


def _clean(raw):
    """Бере з raw лише відомі та коректні поля, решту замінює значеннями за замовчуванням."""
    result = dict(DEFAULTS)
    if not isinstance(raw, dict):
        return result
    for key in ("host", "username"):
        value = raw.get(key)
        if isinstance(value, str) and value.strip():
            result[key] = value.strip()
    port = raw.get("api_port")
    if isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535:
        result["api_port"] = port
    result["use_ssl"] = raw.get("use_ssl") is True
    wb = raw.get("winbox_path")
    if isinstance(wb, str):
        result["winbox_path"] = wb.strip()
    for key in ("bg_dark", "bg_light"):
        value = raw.get(key)
        if isinstance(value, str) and len(value.strip()) == 7 and value.strip()[0] == "#" \
                and all(c in "0123456789abcdefABCDEF" for c in value.strip()[1:]):
            result[key] = value.strip().upper()
    style = raw.get("ui_style")
    result["ui_style"] = style if isinstance(style, int) and not isinstance(style, bool) else 1
    if raw.get("theme") in THEMES:
        result["theme"] = raw["theme"]
    custom = raw.get("custom_accent")
    if isinstance(custom, str) and len(custom) == 7 and custom[0] == "#" and all(c in "0123456789abcdefABCDEF" for c in custom[1:]):
        result["custom_accent"] = custom.upper()
    wan = raw.get("wan_names")
    if isinstance(wan, str) and wan.strip():
        result["wan_names"] = wan.strip()
    if raw.get("accent") in ACCENTS:
        result["accent"] = raw["accent"]
    result["log_height"] = lp.clamp_int(raw.get("log_height"), lp.LOG_MIN, lp.LOG_MAX, lp.LOG_DEFAULT)
    result["table_font"] = lp.clamp_int(raw.get("table_font"), lp.FONT_MIN, lp.FONT_MAX, lp.FONT_DEFAULT)
    result["window"] = lp.valid_window(raw.get("window"))
    result["maximized"] = raw.get("maximized") is True
    result["dialog_sizes"] = lp.clean_dialog_sizes(raw.get("dialog_sizes"))
    for key in ("glass_buttons", "glass_tabs"):
        value = raw.get(key, DEFAULTS[key])
        result[key] = max(0, min(90, value)) if isinstance(value, int) and not isinstance(value, bool) else DEFAULTS[key]
    order = raw.get("tab_order")
    result["tab_order"] = [s for s in order if isinstance(s, str)][:30] if isinstance(order, list) else []
    return result


def load_settings(path=SETTINGS_FILE):
    """Читає налаштування. Якщо файлу немає або він пошкоджений, повертає значення за замовчуванням."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return _clean(json.load(f))
    except (OSError, ValueError):
        return dict(DEFAULTS)


def save_settings(data, path=SETTINGS_FILE):
    """Зберігає налаштування. Повертає True, якщо вдалося, False, якщо ні (програма не падає)."""
    tmp_path = path + ".tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(_clean(data), f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
        return True
    except OSError:
        return False
