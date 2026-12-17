"""Застосовує єдиний стиль (день/ніч + акцент) до всіх віджетів вікна одним проходом."""
import customtkinter as ctk

from ui_theme import DARK, LIGHT, darken, is_valid_hex, lighten, mix, on_color


def _pair(key):
    return (LIGHT[key], DARK[key])


def segment_colors(accent):
    """Кольори перемикача-«таблетки»: фон і активний сегмент (світлий або темний залежно від теми)."""
    bg = (LIGHT["surface2"], DARK["surface2"])
    selected = (mix("#FFFFFF", accent, 0.38), mix(DARK["surface"], accent, 0.32))
    hover = (mix("#FFFFFF", accent, 0.50), mix(DARK["surface"], accent, 0.42))
    idle_hover = (darken(LIGHT["surface2"], 0.05), DARK["border"])
    return bg, selected, hover, idle_hover


def restyle(root, accent, hover):
    """Проходить усі віджети в root і виставляє кольори за типом. Кнопки не чіпає (їх фарбує застосунок)."""
    for w in root.winfo_children():
        name = type(w).__name__
        try:
            if name == "CTkEntry":
                w.configure(fg_color=_pair("surface2"), border_color=_pair("border"), text_color=_pair("text"),
                            placeholder_text_color=_pair("muted"))
            elif name == "CTkOptionMenu":
                w.configure(fg_color=accent, button_color=hover, button_hover_color=hover, text_color=on_color(accent),
                            dropdown_fg_color=_pair("surface"), dropdown_text_color=_pair("text"),
                            dropdown_hover_color=_pair("surface2"))
            elif name == "CTkSegmentedButton":
                bg, selected, sel_hover, idle_hover = segment_colors(accent)
                w.configure(fg_color=bg, unselected_color=bg, unselected_hover_color=idle_hover, selected_color=selected,
                            selected_hover_color=sel_hover, text_color=_pair("text"))
            elif name == "CTkCheckBox":
                w.configure(fg_color=accent, hover_color=hover, border_color=_pair("border"), text_color=_pair("text"),
                            checkmark_color=on_color(accent))
            elif name == "CTkTextbox":
                w.configure(fg_color=_pair("surface2"), text_color=_pair("text"))
        except Exception:
            pass          # віджет не підтримує якийсь параметр — просто пропускаємо
        restyle(w, accent, hover)


_PATCHED = {"done": False}


def install_button_contrast():
    """Кнопка із заливкою hex-кольору автоматично отримує читабельний текст (темний на яскравій, білий на темній).

    Працює при створенні кнопки й при кожній зміні її fg_color, тому потрібні кольори не треба ставити вручну."""
    if _PATCHED["done"]:
        return
    _PATCHED["done"] = True
    original_init, original_configure = ctk.CTkButton.__init__, ctk.CTkButton.configure

    def _fill(kwargs):
        fill = kwargs.get("fg_color")
        return fill if isinstance(fill, str) and is_valid_hex(fill) else None

    def init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        fill = _fill(kwargs)
        if fill and "text_color" not in kwargs:
            original_configure(self, text_color=on_color(fill))

    def configure(self, require_redraw=False, **kwargs):
        fill = _fill(kwargs)
        if fill and "text_color" not in kwargs:
            kwargs["text_color"] = on_color(fill)
        return original_configure(self, require_redraw=require_redraw, **kwargs)

    ctk.CTkButton.__init__, ctk.CTkButton.configure = init, configure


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
