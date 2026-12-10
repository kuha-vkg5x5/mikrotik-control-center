"""Єдиний «округлий» стиль для всіх елементів вікна customtkinter."""

# Кнопки, поля й меню роблять «пігулками»: радіус = половина висоти.
PILL = {"CTkButton", "CTkEntry", "CTkOptionMenu", "CTkSegmentedButton"}

# Решті елементів задаємо фіксований радіус.
FIXED = {
    "CTkFrame": 24,
    "CTkTabview": 20,
    "CTkTextbox": 18,
    "CTkCheckBox": 12,
}


def round_widgets(root):
    """Проходить усі елементи всередині root і заокруглює їх. Повертає кількість змінених."""
    changed = 0
    for widget in root.winfo_children():
        name = type(widget).__name__
        try:
            if name in PILL:
                widget.configure(corner_radius=max(int(widget.cget("height")) // 2, 0))
                changed += 1
            elif name in FIXED:
                widget.configure(corner_radius=FIXED[name])
                changed += 1
        except Exception:
            pass  # якщо елемент не підтримує corner_radius, просто пропускаємо
        changed += round_widgets(widget)
    return changed
