"""Сучасна палітра (темна, фіолетово-помаранчева) та чиста логіка для карток статистики.

Тут немає віджетів, тому все легко тестується без вікна.
"""

# Основні кольори. «surface» — картки, «bg» — фон вікна.
DARK = {
    "bg": "#0B0B10",
    "surface": "#14141B",
    "surface2": "#1C1C26",
    "border": "#2A2A38",
    "text": "#F2F2F7",
    "muted": "#8E8EA0",
    "chart_bg": "#14141B",
    "grid": "#262633",
}
LIGHT = {
    "bg": "#F3F3F8",
    "surface": "#FFFFFF",
    "surface2": "#ECECF4",
    "border": "#DADAE6",
    "text": "#15151D",
    "muted": "#6B6B7C",
    "chart_bg": "#FFFFFF",
    "grid": "#E2E2EC",
}

GOOD = "#34C759"
BAD = "#FF453A"
VIOLET = "#6C5CE7"
VIOLET_HOVER = "#5546C8"
ORANGE = "#E8590C"
CYAN = "#2EC4B6"

# Акценти для кнопок: назва -> (колір, колір при наведенні)
ACCENT_COLORS = {
    "Violet": (VIOLET, VIOLET_HOVER),
    "Blue": ("#1F6AA5", "#144870"),
    "Green": ("#2FA572", "#106A43"),
    "MikroTik Orange": ("#D95B26", "#A63E12"),
}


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
