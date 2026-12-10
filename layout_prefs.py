"""Розміри вікон і панелей: межі, розбір/виправлення геометрії, пам'ять розмірів діалогів. Без GUI."""
import re

LOG_MIN, LOG_MAX, LOG_DEFAULT = 50, 600, 80
FONT_MIN, FONT_MAX, FONT_DEFAULT = 10, 18, 11
WIN_MIN = (900, 560)
PRESETS = {"standard": (1280, 760), "large": (1500, 900)}
DIALOG_MIN, DIALOG_MAX = 320, 4000
MAX_DIALOG_KEYS = 20
_GEOM = re.compile(r"^(\d{3,4})x(\d{3,4})(?:([+-]\d+)([+-]\d+))?$")


def clamp_int(value, lo, hi, default):
    """Ціле з value в межах [lo, hi]; сміття (рядок, None, bool) -> default."""
    if isinstance(value, bool):
        return default
    try:
        number = int(float(value))
    except (TypeError, ValueError, OverflowError):
        return default
    return max(lo, min(hi, number))


def max_log_height(window_height):
    """Панель логів не має займати більше 60% висоти вікна."""
    return max(LOG_MIN, min(LOG_MAX, int(window_height * 0.6)))


def parse_geometry(text):
    """'1280x760+10+20' -> (w, h, x, y); без позиції x,y = None; некоректне -> None."""
    m = _GEOM.match(str(text or "").strip())
    if not m:
        return None
    w, h = int(m.group(1)), int(m.group(2))
    x = int(m.group(3)) if m.group(3) else None
    y = int(m.group(4)) if m.group(4) else None
    return w, h, x, y


def fit_geometry(w, h, x, y, screen_w, screen_h):
    """Вписує вікно в екран: розмір не менший за мінімум і не більший за екран, позиція не за межами екрана."""
    w = max(WIN_MIN[0], min(int(w), screen_w))
    h = max(WIN_MIN[1], min(int(h), screen_h))
    if x is None or y is None:
        x, y = (screen_w - w) // 2, max(0, (screen_h - h) // 3)
    x = max(0, min(int(x), screen_w - min(w, 200)))
    y = max(0, min(int(y), screen_h - 100))
    return f"{w}x{h}+{x}+{y}"


def valid_window(text):
    """Перевірка для settings: рядок геометрії з розумними межами або ''."""
    p = parse_geometry(text)
    if p and WIN_MIN[0] <= p[0] <= DIALOG_MAX and WIN_MIN[1] <= p[1] <= DIALOG_MAX:
        return str(text).strip()
    return ""


def clean_dialog_sizes(raw):
    """{ключ: [w, h]} лише з коректних записів (до MAX_DIALOG_KEYS)."""
    result = {}
    if not isinstance(raw, dict):
        return result
    for key, val in raw.items():
        if (isinstance(key, str) and key and isinstance(val, (list, tuple)) and len(val) == 2
                and all(isinstance(n, (int, float)) and not isinstance(n, bool) for n in val)):
            w, h = int(val[0]), int(val[1])
            if DIALOG_MIN <= w <= DIALOG_MAX and DIALOG_MIN <= h <= DIALOG_MAX:
                result[key] = [w, h]
        if len(result) >= MAX_DIALOG_KEYS:
            break
    return result


class SizeMemory:
    """Запам'ятовує розміри діалогів у словнику (він же зберігається в settings.json)."""

    def __init__(self, sizes, save=lambda: None):
        self.sizes, self._save = sizes, save

    def get(self, key, default, limit=None):
        """(w, h) для key або default; не більше limit=(w, h) (розмір екрана)."""
        w, h = self.sizes.get(key, default) if key in self.sizes else default
        if limit:
            w, h = min(w, limit[0]), min(h, limit[1])
        return max(DIALOG_MIN, int(w)), max(DIALOG_MIN, int(h))

    def set(self, key, w, h):
        if not (DIALOG_MIN <= w <= DIALOG_MAX and DIALOG_MIN <= h <= DIALOG_MAX):
            return False                 # напр. вікно ще не розгорнулося
        if self.sizes.get(key) == [w, h]:
            return True
        if key not in self.sizes and len(self.sizes) >= MAX_DIALOG_KEYS:
            return False
        self.sizes[key] = [int(w), int(h)]
        self._save()
        return True

    def reset(self):
        self.sizes.clear()
        self._save()
