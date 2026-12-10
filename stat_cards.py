"""Картки зі статистикою: велике число, стрілка зі зміною та підпис із кольоровою крапкою."""
import customtkinter as ctk

from ui_theme import delta_info, format_count, palette


class StatCard(ctk.CTkFrame):
    def __init__(self, master, title, dot_color, unit="", good_when_up=True):
        super().__init__(master, corner_radius=18)
        self._unit = unit
        self._good_up = good_when_up
        self._prev = None
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(anchor="w", padx=16, pady=(10, 0))
        self.value_lbl = ctk.CTkLabel(row, text="-", font=("Consolas", 28, "bold"))
        self.value_lbl.pack(side="left")
        self.unit_lbl = ctk.CTkLabel(row, text=unit, font=("Segoe UI", 12), text_color="#8E8EA0")
        self.unit_lbl.pack(side="left", padx=(4, 8), pady=(8, 0))
        self.delta_lbl = ctk.CTkLabel(row, text="", font=("Consolas", 16, "bold"))
        self.delta_lbl.pack(side="left", pady=(6, 0))
        cap = ctk.CTkFrame(self, fg_color="transparent")
        cap.pack(anchor="w", padx=16, pady=(0, 10))
        ctk.CTkLabel(cap, text="●", font=("Segoe UI", 10), text_color=dot_color).pack(side="left")
        self.caption = ctk.CTkLabel(cap, text=title, font=("Segoe UI", 12), text_color="#8E8EA0")
        self.caption.pack(side="left", padx=(4, 0))

    def set_value(self, value, show_delta=True):
        """Показує нове число; стрілка рахується відносно попереднього значення."""
        if value is None:
            text = "-"
        elif isinstance(value, int):
            text = format_count(value)
        else:
            text = f"{value:g}" if isinstance(value, float) else str(value)
        self.value_lbl.configure(text=text)
        arrow, pct, color = ("", "", None)
        if show_delta and value is not None:
            arrow, pct, color = delta_info(self._prev, value, self._good_up)
        self.delta_lbl.configure(text=f"{arrow}{pct}" if arrow else "", text_color=color or "#8E8EA0")
        if value is not None:
            self._prev = value

    def reset(self):
        self._prev = None
        self.set_value(None)

    def apply_palette(self, mode):
        pal = palette(mode)
        self.configure(fg_color=pal["surface2"])


class StatRow(ctk.CTkFrame):
    """Ряд карток однакової ширини."""

    def __init__(self, master, specs):
        super().__init__(master, fg_color="transparent")
        self.cards = {}
        for i, (key, title, dot, unit, good_up) in enumerate(specs):
            card = StatCard(self, title, dot, unit, good_up)
            card.grid(row=0, column=i, sticky="nsew", padx=4)
            self.columnconfigure(i, weight=1, uniform="stat")
            self.cards[key] = card

    def set(self, key, value, show_delta=True):
        self.cards[key].set_value(value, show_delta)

    def reset(self):
        for c in self.cards.values():
            c.reset()

    def apply_palette(self, mode):
        for c in self.cards.values():
            c.apply_palette(mode)
