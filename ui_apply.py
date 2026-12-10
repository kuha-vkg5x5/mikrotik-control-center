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
                            unselected_hover_color=(darken(LIGHT["border"], 0.06), DARK["border"]), selected_color=(LIGHT["surface"], accent),
                            selected_hover_color=(LIGHT["surface"], hover), text_color=_pair("text"))
            elif name == "CTkCheckBox":
                w.configure(fg_color=accent, hover_color=hover, border_color=_pair("border"), text_color=_pair("text"))
            elif name == "CTkTextbox":
                w.configure(fg_color=_pair("surface2"), text_color=_pair("text"))
        except Exception:
            pass          # віджет не підтримує якийсь параметр — просто пропускаємо
        restyle(w, accent, hover)
