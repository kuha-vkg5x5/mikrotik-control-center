"""Єдиний шрифт інтерфейсу. Щоб змінити шрифт усієї програми, змініть UI_FONT нижче.

Таблиці (список пристроїв, тунелі, правила, історія) лишаються моноширинними, інакше колонки «попливуть».
"""
UI_FONT = "Times New Roman"
MONO_FONT = "Consolas"
SIZE_BONUS = 1          # Times виглядає дрібнішим за Segoe UI при тому ж розмірі, тому +1 пункт
DEFAULT_SIZE = 13


def ui_font(size, weight=None):
    """Кортеж шрифту для tk/customtkinter: ui_font(12, 'bold')."""
    size = int(size) + SIZE_BONUS
    return (UI_FONT, size, weight) if weight else (UI_FONT, size)


def mono_font(size):
    return (MONO_FONT, int(size))


def apply_default_font():
    """Задає шрифт за замовчуванням для віджетів без явного шрифту (кнопки, поля, меню). Викликати до створення вікон."""
    import customtkinter as ctk
    cfg = ctk.ThemeManager.theme.setdefault("CTkFont", {})
    cfg["family"] = UI_FONT
    cfg["size"] = DEFAULT_SIZE + SIZE_BONUS
    for value in list(cfg.values()):         # на випадок вкладених налаштувань для окремих ОС
        if isinstance(value, dict):
            value["family"] = UI_FONT
            value["size"] = DEFAULT_SIZE + SIZE_BONUS
    return cfg
