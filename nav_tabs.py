"""Бічна панель навігації (як у сучасних дашбордах) замість верхніх вкладок.

API схожий на CTkTabview: add(name) -> frame, set(name), get(). Кожна сторінка — «картка» із заголовком.
"""
import tkinter as tk

import customtkinter as ctk

from icons import draw_icon
from ui_theme import DARK, LIGHT, get_accent, glass_border, glass_fill, lighten, mix, palette
from fonts import ui_font


def _pair(key):
    return (LIGHT[key], DARK[key])


def selected_bg(mode, accent):
    """Фон активного пункту: світла підкладка акценту (день) або приглушений акцент (ніч)."""
    pal = palette(mode)
    return lighten(accent, 0.88) if str(mode).lower() == "light" else mix(pal["surface"], accent, 0.28)


class _NavItem(tk.Canvas):
    DRAG_START = 6          # px руху, після якого натискання вважається перетягуванням, а не кліком

    def __init__(self, master, label, icon, command, height=48, on_drag=None, on_drop=None):
        super().__init__(master, height=height, highlightthickness=0, bd=0, cursor="hand2")
        self.label, self.icon, self.command = label, icon, command
        self.selected = False
        self.hover = False
        self.bind("<Configure>", lambda e: self.redraw())
        self.on_drag, self.on_drop = on_drag, on_drop
        self._press_y, self._dragging = None, False
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._motion)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))

    def _press(self, event):
        self._press_y, self._dragging = event.y_root, False

    def _motion(self, event):
        if self._press_y is None or self.on_drag is None:
            return
        if not self._dragging and abs(event.y_root - self._press_y) >= self.DRAG_START:
            self._dragging = True
            self.configure(cursor="fleur")
            self.redraw()
        if self._dragging:
            self.on_drag(self, event.y_root)

    def _release(self, event):
        was_dragging, self._press_y, self._dragging = self._dragging, None, False
        self.configure(cursor="hand2")
        if was_dragging:
            self.redraw()
            if self.on_drop:
                self.on_drop(self)
        else:
            self.command()

    def _set_hover(self, value):
        self.hover = value
        self.redraw()

    def redraw(self):
        """Плитка зі скляною заливкою (прозорість налаштовується у «Вигляді») і значком у квадратному «бейджі»."""
        mode = ctk.get_appearance_mode()
        pal = palette(mode)
        accent = get_accent()
        self.delete("all")
        self.configure(bg=pal["surface"])
        w, h = self.winfo_width(), self.winfo_height()
        if w < 20:
            return
        boost = 0.16 if self.selected else (0.10 if (self.hover or self._dragging) else 0.0)
        fill = glass_fill("tabs", mode, under=pal["surface"], boost=boost)
        if self.selected:
            fill = mix(fill, accent, 0.22)
        border = accent if self.selected else glass_border(mode, under=pal["surface"], strength=0.28 if self.hover else 0.16)
        self._round(5, 3, w - 5, h - 3, 14, fill, border, 2 if self.selected else 1)
        badge = min(h - 14, 30)
        bx, by = 14, (h - badge) / 2
        self._round(bx, by, bx + badge, by + badge, 9, mix(fill, accent, 0.30 if self.selected else 0.12), "", 0)
        color = accent if self.selected else pal["text"]
        draw_icon(self, self.icon, color, size=18, x=bx + (badge - 18) / 2, y=by + (badge - 18) / 2)
        self.create_text(bx + badge + 12, h / 2, text=self.label, anchor="w", fill=pal["text"] if self.selected else pal["muted"],
                         font=ui_font(11, "bold" if self.selected else "normal"))

    def _round(self, x1, y1, x2, y2, r, fill, outline="", width=1):
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
               x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        self.create_polygon(pts, smooth=True, fill=fill, outline=outline or fill, width=width)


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
        self.head = head
        self.nav.pack(fill="x", padx=6, pady=4)
        self.sidebar.bind("<Configure>", lambda e: self._fit_items())
        self.bottom = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.bottom.pack(side="bottom", fill="x", padx=10, pady=12)
        self.content = ctk.CTkFrame(self, fg_color="transparent")
        self.content.pack(side="right", fill="both", expand=True)
        self._pages, self._items, self._current = {}, {}, None
        self._order = []
        self.on_reorder = None         # функція(список назв): викликається після зміни порядку вкладок
        self.on_change = None          # функція(name): викликається після переходу на іншу вкладку

    def add(self, name, label=None, icon="monitor"):
        page = ctk.CTkFrame(self.content, corner_radius=20, fg_color=_pair("surface"))
        page.pack_propagate(False)           # сторінка не росте за вмістом, тож нижні кути не обрізаються рамкою вікна
        title = ctk.CTkLabel(page, text=(label or name).upper(), font=ui_font(20), anchor="w",
                             text_color=_pair("muted"))
        title.pack(fill="x", padx=18, pady=(12, 0))
        # вміст лежить у внутрішній рамці з відступами: інакше вона перекриває закруглені кути сторінки
        body = ctk.CTkFrame(page, fg_color="transparent", corner_radius=0)
        body.pack(fill="both", expand=True, padx=8, pady=(0, 10))
        item = _NavItem(self.nav, label or name, icon, lambda n=name: self.set(n), on_drag=self._drag, on_drop=self._drop)
        item.pack(fill="x", pady=2)
        self._pages[name], self._items[name] = page, item
        self._order.append(name)
        if self._current is None:
            self.set(name)
        return body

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

    def _fit_items(self):
        """У низькому вікні пункти меню стискаються (до 28 px), щоб усі вміщались у бічну панель."""
        n = len(self._items)
        if not n:
            return
        avail = self.sidebar.winfo_height() - self.head.winfo_reqheight() - 40
        height = max(30, min(48, avail // n - 2))
        for item in self._items.values():
            if int(item.cget("height")) != height:
                item.configure(height=height)

    # ---------- порядок вкладок ----------
    def order(self):
        return list(self._order)

    def apply_order(self, names):
        """Виставляє збережений порядок (невідомі назви ігноруються, нові вкладки лишаються в кінці)."""
        wanted = [n for n in names if n in self._items]
        self._order = wanted + [n for n in self._order if n not in wanted]
        self._repack()

    def _repack(self):
        for name in self._order:
            self._items[name].pack_forget()
        for name in self._order:
            self._items[name].pack(fill="x", pady=2)

    def move(self, name, target):
        """Переносить вкладку на позицію target (0 — зверху)."""
        if name not in self._order:
            return False
        target = max(0, min(len(self._order) - 1, int(target)))
        if self._order.index(name) == target:
            return False
        self._order.remove(name)
        self._order.insert(target, name)
        self._repack()
        return True

    def _drag(self, item, y_root):
        name = next((n for n, i in self._items.items() if i is item), None)
        slot = max(1, item.winfo_height() + 4)
        self.move(name, int((y_root - self.nav.winfo_rooty()) // slot))

    def _drop(self, item):
        if self.on_reorder:
            self.on_reorder(self.order())

    def get(self):
        return self._current

    def refresh(self):
        """Перемальовує іконки й підсвітку (після зміни теми чи акценту)."""
        self.brand.configure(text_color=get_accent())
        for item in self._items.values():
            item.redraw()
