"""Застосовує єдиний стиль (день/ніч + акцент) до всіх віджетів вікна одним проходом."""
from ui_theme import DARK, LIGHT, darken


def _pair(key):
    return (LIGHT[key], DARK[key])


def restyle(root, accent, hover):
    """Проходить усі віджети в root і виставляє кольори за типом. Кнопки не чіпає (їх фарбує застосунок)."""
    for w in root.winfo_children():
        name = type(w).__name__
        try:
            if name == "CTkEntry":
                w.configure(fg_color=_pair("surface2"), border_color=_pair("border"), text_color=_pair("text"),
                            placeholder_text_color=_pair("muted"))
            elif name == "CTkOptionMenu":
                w.configure(fg_color=accent, button_color=hover, button_hover_color=hover,
                            dropdown_fg_color=_pair("surface"), dropdown_text_color=_pair("text"),
                            dropdown_hover_color=_pair("surface2"))
            elif name == "CTkSegmentedButton":
                seg_bg = (LIGHT["border"], DARK["surface2"])
                w.configure(fg_color=seg_bg, unselected_color=seg_bg,
                            unselected_hover_color=(darken(LIGHT["border"], 0.06), DARK["border"]), selected_color=accent,
                            selected_hover_color=hover, text_color=_pair("text"))
            elif name == "CTkCheckBox":
                w.configure(fg_color=accent, hover_color=hover, border_color=_pair("border"), text_color=_pair("text"))
            elif name == "CTkTextbox":
                w.configure(fg_color=_pair("surface2"), text_color=_pair("text"))
        except Exception:
            pass          # віджет не підтримує якийсь параметр — просто пропускаємо
        restyle(w, accent, hover)


RECOLOR_ATTRS = ("fg_color", "border_color", "text_color", "placeholder_text_color", "hover_color", "button_color",
                 "button_hover_color", "unselected_color", "selected_color", "unselected_hover_color", "selected_hover_color",
                 "dropdown_fg_color", "dropdown_text_color", "dropdown_hover_color")


def _map_color(value, mapping):
    """Колір або пара (світлий, темний): повертає змінене значення або None, якщо нічого не змінилось."""
    if isinstance(value, str):
        return mapping.get(value.upper())
    if isinstance(value, (tuple, list)):
        new = [mapping.get(v.upper(), v) if isinstance(v, str) else v for v in value]
        return tuple(new) if new != list(value) else None
    return None


def recolor(widget, mapping):
    """Після зміни кольору фону проходить усі віджети (і відкриті вікна) та міняє старі кольори палітри на нові."""
    if not mapping:
        return
    for attr in RECOLOR_ATTRS:
        new = _map_color(getattr(widget, "_" + attr, None), mapping)
        if new is not None:
            try:
                widget.configure(**{attr: new})
            except Exception:
                pass
    for child in widget.winfo_children():
        recolor(child, mapping)
