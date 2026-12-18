"""Віджет «Топологія»: малюнок мережі, панель деталей вибраного пристрою та стрічка подій."""
import time
import tkinter as tk

import customtkinter as ctk

from tkinter import font as tkfont

from netmodel import (build_topology, device_label, diff_devices, event_tag,
                      format_device_details)
from topology_glyphs import draw_glyph
from topology_icons import icon_kind_for_device, icon_kind_for_port
from topology_tree import layout_tree
from topology_pos import (MARGIN, apply_manual, clamp_point, load_positions, pos_path, save_positions,
                          to_fraction)
from stat_cards import StatRow
from ui_theme import DARK as _D, LIGHT as _L, get_accent, mix, on_color
from fonts import ui_font

ONLINE = "#2ECC71"
OFFLINE = "#E74C3C"
WARN = "#FF9F1C"
ROUTER = "#F28C45"
LINK = "#2F8FE6"

PALETTES = {name: {"bg": p["surface2"], "edge": mix(p["border"], p["muted"], 0.35), "text": p["text"],
                   "node": p["surface"], "muted": p["muted"]}
            for name, p in (("dark", _D), ("light", _L))}
MAX_EVENT_LINES = 200
BRANCH_COLORS = ("#2EC4B6", "#5B8DEF", "#F28C45", "#A78BFA", "#F2698A", "#E9C46A", "#34C759")   # кольори гілок (порти)
DETAILS_HINT = "Клікніть по пристрою, щоб побачити деталі.\nПлитки можна перетягувати, а кнопкою «−» згортати гілку."
HINT = "Немає даних. Підключіться до роутера й натисніть «Оновити зараз»."


class TopologyView(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, fg_color="transparent")
        self._prev = None            # попередній знімок для пошуку подій
        self.topology = None
        self.layout = None
        self.devices = {}            # key -> пристрій
        self.selected = None         # key вибраного пристрою
        self._hits = []              # (id, x, y, радіус) для кліків і перетягування
        self.manual = {}             # id вузла -> (частка_x, частка_y): ручні позиції
        self._pos_router = None      # для якого роутера завантажені позиції
        self._drag = None
        self._redraw_job = None      # відкладене перемальовування (не частіше ~60 разів на секунду)
        self.collapsed = set()       # id портів, гілки яких згорнуті
        self._scroll = 0             # зсув по вертикалі, коли гілок більше, ніж вміщується
        self._fonts = {}

        self.cards = StatRow(self, [
            ("total", "Пристроїв", "#F28C45", "", True),
            ("online", "Онлайн", ONLINE, "", True),
            ("offline", "Офлайн", OFFLINE, "", False),
        ])
        self.cards.pack(fill="x", pady=(0, 4))

        middle = ctk.CTkFrame(self, fg_color="transparent")
        middle.pack(fill="both", expand=True)
        frame = ctk.CTkFrame(middle, corner_radius=18, fg_color=(_L["surface2"], _D["surface2"]))   # рамка дає закруглені кути полотну
        frame.pack(side="left", fill="both", expand=True, padx=(5, 6), pady=2)
        self.canvas = tk.Canvas(frame, highlightthickness=0, bd=0, height=300)
        self.canvas.pack(fill="both", expand=True, padx=10, pady=10)
        side = ctk.CTkFrame(middle, fg_color="transparent", width=300)
        side.pack(side="right", fill="y", padx=(0, 5), pady=2)
        side.pack_propagate(False)
        self.details = ctk.CTkTextbox(side, font=ui_font(12), wrap="word")
        self.details.pack(fill="both", expand=True, pady=(0, 5))
        self.events = ctk.CTkTextbox(side, height=125, font=ui_font(11), wrap="word")
        self.events.pack(fill="x")
        for tag, color in (("good", ONLINE), ("bad", OFFLINE), ("warn", WARN)):
            self.events.tag_config(tag, foreground=color)
        self._set_text(self.events, "Журнал подій: тут з'являтимуться підключення й відключення пристроїв.\n")
        self._set_text(self.details, DETAILS_HINT)

        self.canvas.bind("<Configure>", lambda e: self._schedule_redraw())
        self.canvas.bind("<Button-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Motion>", self._on_hover)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Button-4>", lambda e: self._on_wheel(e, 120))
        self.canvas.bind("<Button-5>", lambda e: self._on_wheel(e, -120))

    # ------------------------------------------------------------ дані

    def show_snapshot(self, snapshot):
        """Приймає знімок із MikroTikManager.get_network_snapshot() і оновлює все."""
        devices = snapshot["devices"]
        events = diff_devices(self._prev, devices)
        self._prev = devices
        self.devices = {d["key"]: d for d in devices}
        self.topology = build_topology(snapshot["router_name"], devices)
        self._sync_positions(self.topology["router"])
        if self.selected not in self.devices:
            self.selected = None
        online = sum(1 for d in devices if d.get("state") == "ONLINE")
        self.cards.set("total", len(devices))
        self.cards.set("online", online)
        self.cards.set("offline", len(devices) - online)
        self.redraw()
        self._show_details()
        self._add_events(events)

    def reset(self):
        """Очищає все (після відключення від роутера)."""
        self._prev = None
        self.topology = None
        self.devices = {}
        self.selected = None
        self.cards.reset()
        self.manual = {}
        self.collapsed = set()
        self._scroll = 0
        self._pos_router = None
        self._drag = None
        self._set_text(self.details, DETAILS_HINT)
        self.redraw()

    # ------------------------------------------------------------ малювання

    def _palette(self):
        return PALETTES["light" if ctk.get_appearance_mode().lower() == "light" else "dark"]

    def _text_w(self, font, text):
        """Ширина тексту з кешем: font.measure — найдорожча частина перемальовування."""
        key = (str(font), text)
        cache = self.__dict__.setdefault("_wcache", {})
        if key not in cache:
            if len(cache) > 2000:
                cache.clear()
            cache[key] = font.measure(text)
        return cache[key]

    def _font(self, size, weight=None):
        key = (size, weight)
        if key not in self._fonts:
            self._fonts[key] = tkfont.Font(font=ui_font(size, weight))
        return self._fonts[key]

    @staticmethod
    def _round(c, x1, y1, x2, y2, r, **kw):
        """Плитка-«таблетка» із повністю закругленими кінцями."""
        r = min(r, (y2 - y1) / 2, (x2 - x1) / 2)
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
               x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return c.create_polygon(pts, smooth=True, **kw)

    def _node_specs(self):
        """Підписи, значки й кольори всіх плиток: {id: dict(text, glyph, color, kind, online)}."""
        pal = self._palette()
        specs = {"router": dict(text=self.topology["router"][:24], glyph="router", branch=get_accent(), kind="router", online=True)}
        for i, port in enumerate(self.topology["ports"]):
            specs[f"port:{port['name']}"] = dict(
                text=f"{port['name']} ({port['online']}/{len(port['devices'])})", glyph=icon_kind_for_port(port["kind"]),
                branch=BRANCH_COLORS[i % len(BRANCH_COLORS)], kind="port", online=True)
            for dev in port["devices"]:
                specs[f"dev:{dev['key']}"] = dict(
                    text=device_label(dev, 18), glyph=icon_kind_for_device(dev), branch=BRANCH_COLORS[i % len(BRANCH_COLORS)],
                    kind="dev", online=dev.get("state") == "ONLINE")
        return specs

    def redraw(self):
        c = self.canvas
        pal = self._palette()
        c.configure(bg=pal["bg"])
        c.delete("all")
        self._hits = []
        w, h = c.winfo_width(), c.winfo_height()
        if w < 80 or h < 80:
            return
        if not self.topology:
            c.create_text(w / 2, h / 2, text=HINT, fill=pal["muted"], font=ui_font(12))
            return

        specs = self._node_specs()
        bold, normal = self._font(10, "bold"), self._font(10)
        widths = {nid: self._text_w(bold if s["kind"] != "dev" else normal, s["text"]) + (62 if s["kind"] != "dev" else 70)
                  for nid, s in specs.items()}
        widths["router"] += 14
        self.layout = layout_tree(self.topology, w, h, widths, self.collapsed, self._scroll)
        self._scroll = self.layout["scroll"]
        nodes = apply_manual(self.layout["nodes"], self.manual, w, h)
        sizes = self.layout["sizes"]
        bg = pal["bg"]
        edge_color = mix(pal["bg"], pal["muted"], 0.55)

        # пунктирні рамки навколо груп пристроїв одного порту
        for pid, ids in self.layout["groups"].items():
            xs = [nodes[i][0] + s for i in ids for s in (-sizes[i][0] / 2, sizes[i][0] / 2)]
            ys = [nodes[i][1] + s for i in ids for s in (-sizes[i][1] / 2, sizes[i][1] / 2)]
            self._round(c, min(xs) - 10, min(ys) - 8, max(xs) + 10, max(ys) + 8, 12, fill="",
                        outline=mix(bg, specs[pid]["branch"], 0.55), dash=(4, 3), width=1)

        # з'єднання: плавні «сходинки» від правого краю батька до лівого краю дитини
        dev_by_id = {f"dev:{k}": d for k, d in self.devices.items()}
        for a_id, b_id in self.layout["edges"]:
            if a_id not in nodes or b_id not in nodes:
                continue
            x1, y1 = nodes[a_id][0] + sizes[a_id][0] / 2, nodes[a_id][1]
            x2, y2 = nodes[b_id][0] - sizes[b_id][0] / 2, nodes[b_id][1]
            xm = (x1 + x2) / 2
            dev = dev_by_id.get(b_id)
            off = dev is not None and dev.get("state") != "ONLINE"
            c.create_line(x1, y1, xm, y1, xm, y2, x2, y2, smooth=True, splinesteps=24, fill=OFFLINE if off else edge_color,
                          width=1 if off else 2, dash=(3, 4) if off else ())

        # плитки
        for nid, spec in specs.items():
            if nid not in nodes:
                continue
            x, y = nodes[nid]
            tw, th = sizes[nid]
            x1, y1, x2, y2 = x - tw / 2, y - th / 2, x + tw / 2, y + th / 2
            branch, online = spec["branch"], spec["online"]
            if spec["kind"] == "router":
                fill, outline, text_color = branch, "", on_color(branch)
            elif spec["kind"] == "port":
                fill, outline = mix(bg, branch, 0.62), ""
                text_color = on_color(fill)
            else:
                fill = mix(bg, branch, 0.30) if online else mix(bg, pal["muted"], 0.22)
                outline = mix(bg, branch, 0.6) if online else ""
                text_color = pal["text"] if online else pal["muted"]
            selected = spec["kind"] == "dev" and nid[4:] == self.selected
            self._round(c, x1, y1, x2, y2, th / 2, fill=fill, outline=pal["text"] if selected else outline,
                        width=2 if selected else 1)
            badge = th - 10
            bx = x1 + 5 + badge / 2
            c.create_oval(bx - badge / 2, y - badge / 2, bx + badge / 2, y + badge / 2,
                          fill=mix(fill, "#000000" if on_color(fill) == "#FFFFFF" else "#FFFFFF", 0.22), outline="")
            draw_glyph(c, spec["glyph"], bx, y, badge * 0.62, text_color)
            font = bold if spec["kind"] != "dev" else normal
            c.create_text(bx + badge / 2 + 9, y, text=spec["text"], anchor="w", fill=text_color, font=font)
            if spec["kind"] == "dev":                              # індикатор стану праворуч
                c.create_oval(x2 - 17, y - 4, x2 - 9, y + 4, fill=ONLINE if online else OFFLINE, outline="")
            self._hits.append((nid, x, y, tw / 2, th / 2))

        # кнопки згортання «−/+» на початку гілок портів
        for pid in (f"port:{p['name']}" for p in self.topology["ports"] if p["devices"]):
            if pid not in nodes:
                continue
            tx, ty = nodes[pid][0] + sizes[pid][0] / 2 + 12, nodes[pid][1]
            closed = pid in self.collapsed
            c.create_oval(tx - 8, ty - 8, tx + 8, ty + 8, fill=bg, outline=specs[pid]["branch"], width=2)
            c.create_line(tx - 4, ty, tx + 4, ty, fill=specs[pid]["branch"], width=2)
            if closed:
                c.create_line(tx, ty - 4, tx, ty + 4, fill=specs[pid]["branch"], width=2)
            self._hits.append((f"toggle:{pid}", tx, ty, 9, 9))

        # легенда
        for i, (color, text) in enumerate(((ONLINE, "онлайн"), (OFFLINE, "офлайн"))):
            x = 12 + i * 78
            c.create_oval(x, h - 18, x + 10, h - 8, fill=color, outline=color)
            c.create_text(x + 15, h - 13, text=text, fill=pal["muted"], font=ui_font(8), anchor="w")
        c.create_text(w - 10, h - 13, text="плитки можна перетягувати · «−» згортає гілку · колесо миші — прокрутка",
                      fill=pal["muted"], font=ui_font(8), anchor="e")

    def _schedule_redraw(self):
        """Об'єднує серію подій (рух миші, зміна розміру) в одне перемальовування."""
        if self._redraw_job is None:
            self._redraw_job = self.after(16, self._run_scheduled_redraw)

    def _run_scheduled_redraw(self):
        self._redraw_job = None
        self.redraw()

    def _flush_redraw(self):
        if self._redraw_job is not None:
            self.after_cancel(self._redraw_job)
            self._redraw_job = None
            self.redraw()

    # ------------------------------------------------------------ позиції

    def _sync_positions(self, router):
        """Підвантажує збережені позиції, коли змінився роутер."""
        if router != self._pos_router:
            self._pos_router = router
            try:
                self.manual = load_positions(pos_path(router))
            except OSError:
                self.manual = {}

    def _save_positions(self):
        if self._pos_router is None:
            return
        try:
            save_positions(pos_path(self._pos_router), self.manual)
        except OSError:
            pass

    def reset_positions(self):
        """Повертає автоматичну розкладку й забуває ручні позиції."""
        self.manual = {}
        self.collapsed = set()
        self._scroll = 0
        self._save_positions()
        self.redraw()

    # ------------------------------------------------------------ події мишею

    def _hit(self, ex, ey):
        for nid, x, y, hw, hh in reversed(self._hits):      # останні намальовані — зверху
            if abs(ex - x) <= hw and abs(ey - y) <= hh:
                return nid, x, y
        return None

    def _on_wheel(self, event, delta=None):
        """Колесо миші прокручує карту, коли гілок більше, ніж вміщується по висоті."""
        step = delta if delta is not None else event.delta
        self._scroll = max(0, self._scroll - int(step / 120 * 40))
        self._schedule_redraw()

    def _on_press(self, event):
        hit = self._hit(event.x, event.y)
        if hit is None:
            self._drag = None
            self.selected = None
        elif hit[0].startswith("toggle:"):
            pid = hit[0][7:]
            self.collapsed.symmetric_difference_update({pid})
            self._drag = None
            self.redraw()
            return
        else:
            nid, x, y = hit
            self._drag = {"id": nid, "dx": x - event.x, "dy": y - event.y,
                          "sx": event.x, "sy": event.y, "moved": False}
            self.selected = nid[4:] if nid.startswith("dev:") else None
        self.redraw()
        self._show_details()

    def _on_drag(self, event):
        d = self._drag
        if not d:
            return
        if not d["moved"] and abs(event.x - d["sx"]) + abs(event.y - d["sy"]) < 5:
            return                                           # дрібний ривок вважаємо кліком
        d["moved"] = True
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        x, y = clamp_point(event.x + d["dx"], event.y + d["dy"], w, h, MARGIN)
        self.manual[d["id"]] = to_fraction(x, y, w, h)
        self.canvas.configure(cursor="fleur")
        self._schedule_redraw()

    def _on_release(self, event):
        d, self._drag = self._drag, None
        self._flush_redraw()
        self.canvas.configure(cursor="hand2" if self._hit(event.x, event.y) else "")
        if d and d["moved"]:
            self._save_positions()

    def _on_hover(self, event):
        if self._drag is None:
            self.canvas.configure(cursor="hand2" if self._hit(event.x, event.y) else "")

    # ------------------------------------------------------------ тексти

    def _show_details(self):
        if self.selected and self.selected in self.devices:
            self._set_text(self.details, format_device_details(self.devices[self.selected]))
        else:
            self._set_text(self.details, DETAILS_HINT)

    @staticmethod
    def _set_text(box, text):
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("end", text)
        box.configure(state="disabled")

    def _add_events(self, events):
        if not events:
            return
        box = self.events
        box.configure(state="normal")
        stamp = time.strftime("%H:%M:%S")
        for kind, _key, text in events:
            box.insert("end", f"[{stamp}] {text}\n", event_tag(kind))
        lines = int(box.index("end-1c").split(".")[0])
        if lines > MAX_EVENT_LINES:
            box.delete("1.0", f"{lines - MAX_EVENT_LINES + 1}.0")
        box.see("end")
        box.configure(state="disabled")
