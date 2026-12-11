"""Бічна панель навігації (як у сучасних дашбордах) замість верхніх вкладок.

API схожий на CTkTabview: add(name) -> frame, set(name), get(). Кожна сторінка — «картка» із заголовком.
"""
import tkinter as tk

import customtkinter as ctk

from icons import draw_icon
from ui_theme import DARK, LIGHT, get_accent, lighten, mix, palette
from fonts import ui_font


def _pair(key):
    return (LIGHT[key], DARK[key])


def selected_bg(mode, accent):
    """Фон активного пункту: світла підкладка акценту (день) або приглушений акцент (ніч)."""
    pal = palette(mode)
    return lighten(accent, 0.88) if str(mode).lower() == "light" else mix(pal["surface"], accent, 0.28)


class _NavItem(tk.Canvas):
    def __init__(self, master, label, icon, command, height=44):
        super().__init__(master, height=height, highlightthickness=0, bd=0, cursor="hand2")
        self.label, self.icon, self.command = label, icon, command
        self.selected = False
        self.hover = False
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Button-1>", lambda e: self.command())
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))

    def _set_hover(self, value):
        self.hover = value
        self.redraw()

    def redraw(self):
        mode = ctk.get_appearance_mode()
        pal = palette(mode)
        accent = get_accent()
        self.delete("all")
        self.configure(bg=pal["surface"])
        w, h = self.winfo_width(), self.winfo_height()
        if w < 20:
            return
        if self.selected or self.hover:
            fill = selected_bg(mode, accent) if self.selected else pal["surface2"]
            self._round(6, 3, w - 6, h - 3, 12, fill)
        if self.selected:
            self.create_rectangle(0, 10, 4, h - 10, fill=accent, outline=accent)
        color = accent if self.selected else pal["muted"]
        draw_icon(self, self.icon, color, size=20, x=18, y=(h - 20) / 2)
        self.create_text(48, h / 2, text=self.label, anchor="w", fill=pal["text"] if self.selected else pal["muted"],
                         font=ui_font(11, "bold" if self.selected else "normal"))

    def _round(self, x1, y1, x2, y2, r, fill):
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
               x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        self.create_polygon(pts, smooth=True, fill=fill, outline="")


class NavTabs(ctk.CTkFrame):
    def __init__(self, master, sidebar_width=200, **kw):
        super().__init__(master, fg_color="transparent", **kw)
        self.sidebar = ctk.CTkFrame(self, width=sidebar_width, corner_radius=20, fg_color=_pair("surface"))
        self.sidebar.pack(side="left", fill="y", padx=(0, 10))
        self.sidebar.pack_propagate(False)
        head = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(16, 10))
        self.brand = ctk.CTkLabel(head, text="MikroTik", font=ui_font(20, "bold"), anchor="w")
        self.brand.pack(fill="x")
        ctk.CTkLabel(head, text="Control Center", font=ui_font(11), anchor="w",
                     text_color=_pair("muted")).pack(fill="x")
        self.nav = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.nav.pack(fill="x", padx=6, pady=4)
        self.bottom = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.bottom.pack(side="bottom", fill="x", padx=10, pady=12)
        self.content = ctk.CTkFrame(self, fg_color="transparent")
        self.content.pack(side="right", fill="both", expand=True)
        self._pages, self._items, self._current = {}, {}, None
        self.on_change = None          # функція(name): викликається після переходу на іншу вкладку

    def add(self, name, label=None, icon="monitor"):
        page = ctk.CTkFrame(self.content, corner_radius=20, fg_color=_pair("surface"))
        title = ctk.CTkLabel(page, text=(label or name).upper(), font=ui_font(20), anchor="w",
                             text_color=_pair("muted"))
        title.pack(fill="x", padx=18, pady=(12, 0))
        item = _NavItem(self.nav, label or name, icon, lambda n=name: self.set(n))
        item.pack(fill="x", pady=1)
        self._pages[name], self._items[name] = page, item
        if self._current is None:
            self.set(name)
        return page

    def set(self, name):
        if name not in self._pages:
            return
        if self._current:
            self._pages[self._current].pack_forget()
            self._items[self._current].selected = False
            self._items[self._current].redraw()
        self._current = name
        self._pages[name].pack(fill="both", expand=True)
        self._items[name].selected = True
        self._items[name].redraw()
        if self.on_change:
            self.on_change(name)

    def get(self):
        return self._current

    def refresh(self):
        """Перемальовує іконки й підсвітку (після зміни теми чи акценту)."""
        self.brand.configure(text_color=get_accent())
        for item in self._items.values():
            item.redraw()
