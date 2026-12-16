"""Палітри (день/ніч), акценти та чиста логіка кольорів і карток статистики.

Тут немає віджетів, тому все легко тестується без вікна.
"""
import colorsys

# Основні кольори. «surface» — картки, «bg» — фон вікна. Дві теми: ніч (DARK) і день (LIGHT).
DARK = {
    "bg": "#151517",
    "surface": "#1F1F23",
    "surface2": "#2A2A2F",
    "border": "#3A3A41",
    "text": "#F3F2F0",
    "muted": "#9C9AA3",
    "chart_bg": "#1F1F23",
    "grid": "#2F2F36",
}
LIGHT = {
    "bg": "#FFF1E6",
    "surface": "#FFFFFF",
    "surface2": "#FFEADB",
    "border": "#F6D9C4",
    "text": "#2D2622",
    "muted": "#9A8576",
    "chart_bg": "#FFFFFF",
    "grid": "#F5E3D4",
}
BASE_PALETTES = {"dark": dict(DARK), "light": dict(LIGHT)}      # заводські кольори (для «Скинути фон»)

GOOD = "#34C759"
BAD = "#FF453A"
VIOLET = "#6C5CE7"
VIOLET_HOVER = "#5546C8"
ORANGE = "#E8590C"
CYAN = "#2EC4B6"

# Готові акценти: назва -> основний колір. Колір «при наведенні» рахується автоматично.
ACCENT_PRESETS = {
    "Orange": "#F28C45",
    "Violet": VIOLET,
    "Blue": "#2F80ED",
    "Teal": "#14B8A6",
    "Green": "#2FA572",
    "MikroTik Orange": "#F2711C",
    "Pink": "#E8478B",
}
CUSTOM_ACCENT = "Custom"
DEFAULT_CUSTOM = "#8E44AD"


def is_valid_hex(text):
    """Рівно '#RRGGBB' (регістр неважливий)."""
    return (isinstance(text, str) and len(text) == 7 and text[0] == "#"
            and all(c in "0123456789abcdefABCDEF" for c in text[1:]))


def hex_to_rgb(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def rgb_to_hex(rgb):
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(c)))) for c in rgb)


def mix(a, b, t):
    """Суміш двох кольорів: t=0 -> a, t=1 -> b."""
    ra, rb = hex_to_rgb(a), hex_to_rgb(b)
    return rgb_to_hex([x + (y - x) * t for x, y in zip(ra, rb)])


def lighten(color, amount):
    return mix(color, "#FFFFFF", amount)


def darken(color, amount):
    return mix(color, "#000000", amount)


def shift_hue(color, degrees):
    r, g, b = (c / 255 for c in hex_to_rgb(color))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb((h + degrees / 360.0) % 1.0, l, s)
    return rgb_to_hex((r * 255, g * 255, b * 255))


def luminance(color):
    r, g, b = (c / 255 for c in hex_to_rgb(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def gradient_for(color):
    """Пара кольорів для градієнтної картки: основний і трохи зсунутий по відтінку/світліший."""
    base = color
    for _ in range(6):                      # затемнюємо, поки біла цифра не стане читабельною
        if luminance(base) < 0.62:
            break
        base = darken(base, 0.15)
    return base, lighten(shift_hue(base, 28), 0.12)


def accent_pair(name, custom_hex=None):
    """(основний, при наведенні) для назви акценту; невідома назва -> Violet, поганий власний колір -> типовий."""
    if name == CUSTOM_ACCENT:
        base = custom_hex if is_valid_hex(custom_hex) else DEFAULT_CUSTOM
    else:
        base = ACCENT_PRESETS.get(name, VIOLET)
    return base.upper(), darken(base, 0.18)


# Сумісність зі старим кодом
ACCENT_COLORS = {name: accent_pair(name) for name in ACCENT_PRESETS}

# Поточний акцент застосунку (змінюється при виборі кольору в «Вигляд»)
_STATE = {"accent": VIOLET}


def set_accent(color):
    if is_valid_hex(color):
        _STATE["accent"] = color.upper()


def get_accent():
    return _STATE["accent"]


def derive_palette(bg, dark):
    """З одного кольору фону робить повну палітру (картки, рамки, сітка, текст) під темну або світлу тему."""
    if dark:
        text = "#F3F2F0"
        pal = {"bg": bg, "surface": lighten(bg, 0.07), "surface2": lighten(bg, 0.13), "border": lighten(bg, 0.22),
               "grid": lighten(bg, 0.16)}
        pal["chart_bg"] = pal["surface"]
    else:
        text = "#2D2622"
        pal = {"bg": bg, "surface": lighten(bg, 0.75), "surface2": darken(bg, 0.03), "border": darken(bg, 0.09),
               "grid": darken(bg, 0.06)}
        pal["chart_bg"] = pal["surface"]
    pal["text"] = text
    pal["muted"] = mix(text, bg, 0.5)
    return pal


def apply_background(mode, bg=None):
    """Змінює палітру теми ('dark'/'light') на місці: bg=None — заводські кольори. Повертає {старий: новий} для зміни вже створених віджетів."""
    dark = str(mode).lower() != "light"
    target = DARK if dark else LIGHT
    new = dict(BASE_PALETTES["dark" if dark else "light"])
    if bg and is_valid_hex(bg):
        new = derive_palette(bg.upper(), dark)
    mapping = {}
    for key, value in new.items():
        old = target[key]
        if old.upper() != value.upper():
            mapping[old.upper()] = value
        target[key] = value
    return mapping


def palette(mode):
    """mode: 'light' або будь-що інше (тоді темна)."""
    return LIGHT if str(mode).lower() == "light" else DARK


def delta_info(prev, cur, good_when_up=True):
    """Зміна значення відносно попереднього: (стрілка, текст '4%', колір).

    Якщо порівнювати нема з чим (prev порожній/0) або значення не змінилось — стрілки немає.
    good_when_up=False означає, що зростання — це погано (наприклад, навантаження CPU).
    """
    try:
        prev = float(prev)
        cur = float(cur)
    except (TypeError, ValueError):
        return "", "", None
    if prev == 0 or prev != prev or cur != cur:
        return "", "", None
    pct = round(abs(cur - prev) / abs(prev) * 100)
    if pct == 0:
        return "", "", None
    up = cur > prev
    good = up if good_when_up else not up
    return ("↑" if up else "↓"), f"{pct}%", (GOOD if good else BAD)


def format_count(value):
    """Ціле число для картки: 1 234 567; від 10 млн — 12.3M. None/сміття -> '-'."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return "-"
    if abs(n) >= 10_000_000:
        return f"{n / 1_000_000:.1f}M"
    return f"{n:,}".replace(",", " ")
