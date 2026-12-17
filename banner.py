"""Градієнтна шапка для вікон: кольоровий «банер» з білим кружечком-іконкою, заголовком і підписом."""
import tkinter as tk

import customtkinter as ctk
from PIL import ImageTk

from stat_cards import RADIUS, glass_image
from ui_theme import get_accent, glass_colors, on_color, palette
from fonts import ui_font


class GradientBanner(tk.Canvas):
    def __init__(self, master, title, symbol, color="accent", subtitle="", height=76):
        self._scale = max(1.0, master.winfo_fpixels("1i") / 96.0)
        super().__init__(master, height=int(height * self._scale), highlightthickness=0, bd=0)
        self.title_text, self.symbol, self.color, self.subtitle = title, symbol, color, subtitle
        self._photo = None
        self.bind("<Configure>", lambda e: self.redraw())

    def set_color(self, color):
        self.color = color
        self.redraw()

    def redraw(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 60 or h < 30:
            return
        s = self._scale
        mode = ctk.get_appearance_mode()
        pal = palette(mode)
        bg = pal["surface"]
        self.configure(bg=bg)
        base = get_accent() if self.color == "accent" else self.color
        left, right, border, _number = glass_colors(base, mode)
        self._photo = ImageTk.PhotoImage(glass_image(w, h, left, right, border, bg, int(RADIUS * s)))
        self.delete("all")
        self.create_image(0, 0, image=self._photo, anchor="nw")
        r = 21 * s
        cx, cy = 22 * s + r, h / 2
        self.create_oval(cx - r - 4 * s, cy - r - 4 * s, cx + r + 4 * s, cy + r + 4 * s, fill=border, outline="", stipple="gray50")
        self.create_oval(cx - r, cy - r, cx + r, cy + r, fill=base, outline="")
        self.create_text(cx, cy - 1 * s, text=self.symbol, fill=on_color(base), font=ui_font(18, "bold"))
        tx = cx + r + 14 * s
        if self.subtitle:
            self.create_text(tx, h / 2 - 11 * s, text=self.title_text, anchor="w", fill=pal["text"], font=ui_font(15, "bold"))
            self.create_text(tx, h / 2 + 12 * s, text=self.subtitle, anchor="w", fill=pal["muted"], font=ui_font(10))
        else:
            self.create_text(tx, h / 2, text=self.title_text, anchor="w", fill=pal["text"], font=ui_font(15, "bold"))
