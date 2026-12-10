"""Вікно «Вікна»: розміри панелі логів, шрифту, головного вікна; скидання всіх розмірів."""
import customtkinter as ctk

import layout_prefs as lp
from banner import GradientBanner
from fonts import ui_font
from ui_apply import restyle
from ui_theme import DARK, LIGHT, accent_pair, get_accent


def _pair(key):
    return (LIGHT[key], DARK[key])


class LayoutDialog(ctk.CTkToplevel):
    """app — головне вікно з методами set_log_height, set_table_font, window_preset, reset_layout та
    атрибутами settings / winfo_height."""

    def __init__(self, parent, app):
        super().__init__(parent)
        self.title("Вікна")
        self.resizable(False, False)
        self.configure(fg_color=_pair("bg"))
        self.transient(parent)
        self.app = app

        card = ctk.CTkFrame(self, corner_radius=24, fg_color=_pair("surface"))
        card.pack(fill="both", expand=True, padx=12, pady=12)
        self.banner = GradientBanner(card, "Розміри вікон", "▭", subtitle="Змінюється одразу")
        self.banner.pack(fill="x", padx=12, pady=(12, 12))

        self.log_lbl, self.log_slider = self._slider(
            card, "Висота панелі логів", lp.LOG_MIN, lp.LOG_MAX, app.settings["log_height"], 25, self._log_changed,
            " px")
        self.font_lbl, self.font_slider = self._slider(
            card, "Розмір шрифту таблиць і логів", lp.FONT_MIN, lp.FONT_MAX, app.settings["table_font"], None,
            self._font_changed, "")

        ctk.CTkLabel(card, text="Головне вікно", font=ui_font(13, "bold")).pack(anchor="w", padx=22, pady=(10, 4))
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=18)
        self.preset_btns = []
        for text, name in (("Стандартне", "standard"), ("Велике", "large"), ("На весь екран", "max")):
            b = ctk.CTkButton(row, text=text, width=118, command=lambda n=name: app.window_preset(n))
            b.pack(side="left", padx=4)
            self.preset_btns.append(b)
        ctk.CTkLabel(card, text="Розмір і положення головного вікна та діалогів запам'ятовуються.\n"
                                "Межу панелі логів можна також перетягнути мишею.",
                     font=ui_font(11), text_color=_pair("muted"), justify="left").pack(anchor="w", padx=22, pady=(8, 2))

        bar = ctk.CTkFrame(card, fg_color="transparent")
        bar.pack(fill="x", padx=18, pady=(10, 16))
        self.reset_btn = ctk.CTkButton(bar, text="Скинути все", width=120, fg_color="#7A7A7A", hover_color="#5A5A5A",
                                       command=self._reset)
        self.reset_btn.pack(side="left")
        self.done_btn = ctk.CTkButton(bar, text="Готово", width=110, command=self.destroy)
        self.done_btn.pack(side="right")
        self.restyle()
        self.bind("<Escape>", lambda e: self.destroy())
        self.after(10, self._place, parent)

    def _slider(self, card, title, lo, hi, value, step, command, unit):
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=22, pady=(4, 0))
        ctk.CTkLabel(head, text=title, font=ui_font(13, "bold")).pack(side="left")
        lbl = ctk.CTkLabel(head, text=f"{value}{unit}", font=ui_font(13), text_color=_pair("muted"))
        lbl.pack(side="right")
        steps = (hi - lo) // step if step else hi - lo
        slider = ctk.CTkSlider(card, from_=lo, to=hi, number_of_steps=steps, width=380,
                               command=lambda v: self._on_slide(v, lbl, unit, command))
        slider.set(value)
        slider.pack(padx=22, pady=(2, 8), anchor="w")
        return lbl, slider

    @staticmethod
    def _on_slide(v, lbl, unit, command):
        v = int(round(v))
        lbl.configure(text=f"{v}{unit}")
        command(v)

    def _log_changed(self, v):
        self.app.set_log_height(v)

    def _font_changed(self, v):
        self.app.set_table_font(v)

    def _reset(self):
        self.app.reset_layout()
        self.log_slider.set(self.app.settings["log_height"])
        self.log_lbl.configure(text=f"{self.app.settings['log_height']} px")
        self.font_slider.set(self.app.settings["table_font"])
        self.font_lbl.configure(text=str(self.app.settings["table_font"]))

    def sync_log_height(self, h):
        """Головне вікно повідомляє нову висоту (коли її змінили перетягуванням)."""
        try:
            self.log_slider.set(h)
            self.log_lbl.configure(text=f"{h} px")
        except Exception:
            pass

    def restyle(self):
        accent = get_accent()
        hover = accent_pair("Custom", accent)[1]
        restyle(self, accent, hover)
        for b in (*self.preset_btns, self.done_btn):
            b.configure(fg_color=accent, hover_color=hover)
        for s in (self.log_slider, self.font_slider):
            s.configure(progress_color=accent, button_color=accent, button_hover_color=hover)
        self.banner.redraw()

    def _place(self, parent):
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        try:
            x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
            y = parent.winfo_rooty() + 70
            self.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
            self.lift()
        except Exception:
            pass
