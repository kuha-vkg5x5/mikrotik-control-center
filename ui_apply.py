"""Застосовує єдиний стиль (день/ніч + акцент) до всіх віджетів вікна одним проходом."""
import customtkinter as ctk

from ui_theme import DARK, LIGHT, darken, get_accent, glass_button_style, glass_fill, is_valid_hex, lighten, mix, on_color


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
                style = glass_button_style()
                w.configure(fg_color=style["fg_color"], button_color=style["hover_color"], button_hover_color=style["border_color"],
                            text_color=_pair("text"), dropdown_fg_color=_pair("surface"), dropdown_text_color=_pair("text"),
                            dropdown_hover_color=_pair("surface2"))
            elif name == "CTkButton":
                apply_glass(w)
            elif name == "CTkSegmentedButton":
                bg, selected, sel_hover, idle_hover = segment_colors(accent)
                w.configure(fg_color=bg, unselected_color=bg, unselected_hover_color=idle_hover, selected_color=selected,
                            selected_hover_color=sel_hover, text_color=_pair("text"))
            elif name == "CTkSlider":
                w.configure(button_color=accent, button_hover_color=hover, progress_color=accent, fg_color=_pair("surface2"))
            elif name == "CTkCheckBox":
                w.configure(fg_color=accent, hover_color=hover, border_color=_pair("border"), text_color=_pair("text"),
                            checkmark_color=on_color(accent))
            elif name == "CTkTextbox":
                w.configure(fg_color=_pair("surface2"), text_color=_pair("text"))
        except Exception:
            pass          # віджет не підтримує якийсь параметр — просто пропускаємо
        restyle(w, accent, hover)


DANGER_FILLS = {"#D9534F", "#FF5555", "#FF453A", "#C0392B"}
NEUTRAL_FILLS = {"#7A7A7A"}


def glass_kind(fill):
    """Яку заливку кнопки замінити склом: 'neutral' (акцент/сірий), 'danger' (червоний) або None (лишити як є)."""
    if isinstance(fill, str) and is_valid_hex(fill):
        up = fill.upper()
        if up in DANGER_FILLS:
            return "danger"
        if up == get_accent().upper() or up in NEUTRAL_FILLS:
            return "neutral"
    return None


def apply_glass(button, kind=None):
    """Робить кнопку скляною (сіро-зелена напівпрозора заливка + тонка рамка). Суцільні кнопки (_solid) не чіпає."""
    if getattr(button, "_solid", False):
        return
    kind = kind or getattr(button, "_glass_kind", None)
    if kind is None:
        return
    button._glass_kind = kind
    style = glass_button_style(danger=(kind == "danger"))
    _ORIGINAL["configure"](button, **style)


def make_solid(button):
    """Головна кнопка (як «Підключитись» на прикладі) лишається яскравою суцільною."""
    button._solid = True
    button._glass_kind = None


_ORIGINAL = {}
_PATCHED = {"done": False}


def install_button_contrast():
    """Кнопка із заливкою hex-кольору автоматично отримує читабельний текст (темний на яскравій, білий на темній).

    Працює при створенні кнопки й при кожній зміні її fg_color, тому потрібні кольори не треба ставити вручну."""
    if _PATCHED["done"]:
        return
    _PATCHED["done"] = True
    original_init, original_configure = ctk.CTkButton.__init__, ctk.CTkButton.configure
    _ORIGINAL["configure"] = original_configure

    def _fill(kwargs):
        fill = kwargs.get("fg_color")
        return fill if isinstance(fill, str) and is_valid_hex(fill) else None

    def init(self, *args, **kwargs):
        self._solid, self._glass_kind = False, None
        original_init(self, *args, **kwargs)
        fill = _fill(kwargs)
        kind = glass_kind(fill)
        if kind and kwargs.get("text", "x") != "":        # кнопки без тексту (зразки кольору) лишаються суцільними
            apply_glass(self, kind)
        elif fill and "text_color" not in kwargs:
            original_configure(self, text_color=on_color(fill))

    def configure(self, require_redraw=False, **kwargs):
        fill = _fill(kwargs)
        kind = glass_kind(fill)
        if kind and not getattr(self, "_solid", False) and self.cget("text") != "":
            for key in ("fg_color", "hover_color", "text_color"):
                kwargs.pop(key, None)
            kwargs.update(glass_button_style(danger=(kind == "danger")))
            self._glass_kind = kind
        elif fill and "text_color" not in kwargs:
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
