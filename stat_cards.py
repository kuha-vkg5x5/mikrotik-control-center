"""Градієнтні картки зі статистикою (як у сучасних дашбордах): велике число, зміна у відсотках, підпис."""
import tkinter as tk
from functools import lru_cache

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

from ui_theme import BAD, GOOD, delta_info, format_count, get_accent, gradient_for, palette
from fonts import ui_font

CARD_HEIGHT = 92          # при масштабі 100%
RADIUS = 18


@lru_cache(maxsize=96)
def card_image(w, h, c1, c2, bg, radius=RADIUS):
    """Картинка картки: діагональний градієнт, напівпрозорі кола-прикраси, заокруглені кути (згладжені)."""
    ss = 2                                                  # малюємо вдвічі більшою й зменшуємо — гладкі краї
    W, H = w * ss, h * ss
    grad = Image.linear_gradient("L").rotate(90).resize((W, H))      # зліва направо
    base = Image.composite(Image.new("RGB", (W, H), c2), Image.new("RGB", (W, H), c1), grad.transpose(Image.FLIP_LEFT_RIGHT))
    deco = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(deco)
    d.ellipse([W - H * 1.1, -H * 0.35, W + H * 0.1, H * 0.85], fill=(255, 255, 255, 34))
    d.ellipse([W - H * 1.65, H * 0.35, W - H * 0.55, H * 1.45], fill=(255, 255, 255, 22))
    base = Image.alpha_composite(base.convert("RGBA"), deco)
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, H - 1], radius=radius * ss, fill=255)
    out = Image.new("RGB", (W, H), bg)
    out.paste(base.convert("RGB"), (0, 0), mask)
    return out.resize((w, h), Image.LANCZOS)


class StatCard(tk.Canvas):
    def __init__(self, master, title, color, unit="", good_when_up=True):
        self._scale = max(1.0, master.winfo_fpixels("1i") / 96.0)
        super().__init__(master, height=int(CARD_HEIGHT * self._scale), highlightthickness=0, bd=0)
        self.title, self.color, self.unit, self._good_up = title, color, unit, good_when_up
        self._prev = None
        self._text, self._delta = "-", None
        self._photo = None
        self.bind("<Configure>", lambda e: self.redraw())

    # ---- дані
    def set_value(self, value, show_delta=True):
        """Показує нове число; стрілка рахується відносно попереднього значення."""
        if value is None:
            self._text = "-"
        elif isinstance(value, int):
            self._text = format_count(value)
        else:
            self._text = f"{value:g}" if isinstance(value, float) else str(value)
        self._delta = None
        if show_delta and value is not None:
            arrow, pct, color = delta_info(self._prev, value, self._good_up)
            if arrow:
                self._delta = (f"{arrow}{pct}", color)
        if value is not None:
            self._prev = value
        self._draw_texts()

    def reset(self):
        self._prev = None
        self.set_value(None)

    # ---- вигляд
    def _colors(self):
        base = get_accent() if self.color == "accent" else self.color
        return gradient_for(base)

    def redraw(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 40 or h < 30:
            return
        bg = palette(ctk.get_appearance_mode())["surface"]
        self.configure(bg=bg)
        c1, c2 = self._colors()
        self._photo = ImageTk.PhotoImage(card_image(w, h, c1, c2, bg, int(RADIUS * self._scale)))
        self.delete("bg")
        self.create_image(0, 0, image=self._photo, anchor="nw", tags="bg")
        self.tag_lower("bg")
        self._draw_texts()

    def _draw_texts(self):
        self.delete("txt")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 40:
            return
        s = self._scale
        vid = self.create_text(18 * s, 14 * s, text=self._text, anchor="nw", fill="#FFFFFF",
                               font=ui_font(21, "bold"), tags="txt")
        x2 = self.bbox(vid)[2]
        if self.unit:
            uid = self.create_text(x2 + 5 * s, 25 * s, text=self.unit, anchor="nw", fill="#EDEBFF",
                                   font=ui_font(10), tags="txt")
            x2 = self.bbox(uid)[2]
        if self._delta:
            text, color = self._delta
            tid = self.create_text(x2 + 18 * s, 24 * s, text=text, anchor="nw", fill=color,
                                   font=ui_font(10, "bold"), tags="txt")
            x1, y1, x3, y3 = self.bbox(tid)
            pill = self.create_rectangle(x1 - 7 * s, y1 - 2 * s, x3 + 7 * s, y3 + 2 * s, fill="#FFFFFF", outline="",
                                         tags="txt")
            self.tag_lower(pill, tid)
        self.create_text(18 * s, h - 14 * s, text=self.title, anchor="sw", fill="#F4F2FF",
                         font=ui_font(10), tags="txt")

    def apply_palette(self, mode=None):
        self.redraw()

    def set_accent(self):
        if self.color == "accent":
            self.redraw()


class StatRow(ctk.CTkFrame):
    """Ряд карток однакової ширини. specs: (key, підпис, колір або 'accent', одиниця, чи зростання — це добре)."""

    def __init__(self, master, specs):
        super().__init__(master, fg_color="transparent")
        self.cards = {}
        for i, (key, title, color, unit, good_up) in enumerate(specs):
            card = StatCard(self, title, color, unit, good_up)
            card.grid(row=0, column=i, sticky="nsew", padx=4)
            self.columnconfigure(i, weight=1, uniform="stat")
            self.cards[key] = card

    def set(self, key, value, show_delta=True):
        self.cards[key].set_value(value, show_delta)

    def reset(self):
        for c in self.cards.values():
            c.reset()

    def apply_palette(self, mode=None):
        for c in self.cards.values():
            c.redraw()

    def set_accent(self):
        for c in self.cards.values():
            c.set_accent()
