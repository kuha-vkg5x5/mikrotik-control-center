"""Віджет «Топологія»: малюнок мережі, панель деталей вибраного пристрою та стрічка подій."""
import time
import tkinter as tk

import customtkinter as ctk

from netmodel import (build_topology, device_label, diff_devices, event_tag,
                      format_device_details)
from topology_icons import draw_node_icon, icon_kind_for_device, icon_kind_for_port
from topology_layout import layout_topology
from topology_pos import (MARGIN, apply_manual, clamp_point, load_positions, pos_path, save_positions,
                          to_fraction)
from stat_cards import StatRow
from ui_theme import DARK as _D, LIGHT as _L, get_accent, mix
from fonts import ui_font

ONLINE = "#2ECC71"
OFFLINE = "#E74C3C"
WARN = "#FF9F1C"
ROUTER = "#6C5CE7"
LINK = "#2F8FE6"

PALETTES = {name: {"bg": p["surface2"], "edge": mix(p["border"], p["muted"], 0.35), "text": p["text"],
                   "node": p["surface"], "muted": p["muted"]}
            for name, p in (("dark", _D), ("light", _L))}
MAX_EVENT_LINES = 200
DETAILS_HINT = "Клікніть по пристрою, щоб побачити деталі.\nЗначки можна перетягувати мишею."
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

        self.cards = StatRow(self, [
            ("total", "Пристроїв", "#6C5CE7", "", True),
            ("online", "Онлайн", ONLINE, "", True),
            ("offline", "Офлайн", OFFLINE, "", False),
        ])
        self.cards.pack(fill="x", pady=(0, 4))

        middle = ctk.CTkFrame(self, fg_color="transparent")
        middle.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(middle, highlightthickness=0, bd=0, height=300)
        self.canvas.pack(side="left", fill="both", expand=True, padx=(5, 6), pady=2)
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
        self._pos_router = None
        self._drag = None
        self._set_text(self.details, DETAILS_HINT)
        self.redraw()

    # ------------------------------------------------------------ малювання

    def _palette(self):
        return PALETTES["light" if ctk.get_appearance_mode().lower() == "light" else "dark"]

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

        self.layout = layout_topology(self.topology, w, h)
        nodes = apply_manual(self.layout["nodes"], self.manual, w, h)
        r = self.layout["node_r"]
        port_by_id = {f"port:{p['name']}": p for p in self.topology["ports"]}
        dev_by_id = {f"dev:{k}": d for k, d in self.devices.items()}
        bg = pal["bg"]

        for a, b in self.layout["edges"]:
            (x1, y1), (x2, y2) = nodes[a], nodes[b]
            dev = dev_by_id.get(b)
            if dev is not None and dev.get("state") != "ONLINE":
                c.create_line(x1, y1, x2, y2, fill=OFFLINE, dash=(3, 4), width=1)
            else:
                c.create_line(x1, y1, x2, y2, fill=LINK, width=2)

        labels = []                                           # підписи малюємо останніми, щоб їх не закривали значки

        def plate(x, y, half):
            c.create_oval(x - half - 2, y - half - 2, x + half + 2, y + half + 2, fill=bg, outline=bg)

        # роутер: глобус перед цегляною стіною
        rx, ry = nodes["router"]
        rh = max(22, int(r * 1.5))
        plate(rx, ry, rh)
        draw_node_icon(c, "router", rx, ry, rh, bg)
        labels.append((rx, ry + rh + 10, self.topology["router"][:22], pal["text"], ui_font(9, "bold")))
        self._hits.append(("router", rx, ry, int(rh * 0.95) + 4))

        # порти
        ph = max(11, int(r * 0.8))
        for pid, port in port_by_id.items():
            x, y = nodes[pid]
            plate(x, y, ph)
            draw_node_icon(c, icon_kind_for_port(port["kind"]), x, y, ph, bg)
            labels.append((x, y + ph + 9, f"{port['name']} ({port['online']}/{len(port['devices'])})", pal["muted"], ui_font(8)))
            self._hits.append((pid, x, y, ph + 4))

        # пристрої
        dh = max(13, int(r * 1.15))
        for did, dev in dev_by_id.items():
            x, y = nodes[did]
            online = dev.get("state") == "ONLINE"
            if dev["key"] == self.selected:
                c.create_rectangle(x - dh - 5, y - dh - 5, x + dh + 5, y + dh + 5, outline=pal["text"], width=2)
            plate(x, y, dh)
            draw_node_icon(c, icon_kind_for_device(dev), x, y, dh, bg, dim=not online)
            dot = max(4, dh // 4)                                   # індикатор стану в куті значка
            cx, cy = x + dh - 1, y - dh + 1
            c.create_oval(cx - dot, cy - dot, cx + dot, cy + dot, fill=ONLINE if online else OFFLINE, outline=bg, width=2)
            labels.append((x, y + dh + 9, device_label(dev), pal["text"] if online else pal["muted"], ui_font(8)))
            self._hits.append((did, x, y, dh + 4))

        for lx, ly, text, color, font in labels:
            c.create_text(min(max(lx, 38), w - 38), ly, text=text, fill=color, font=font)

        # легенда
        for i, (color, text) in enumerate(((ONLINE, "онлайн"), (OFFLINE, "офлайн"))):
            x = 12 + i * 78
            c.create_oval(x, h - 18, x + 10, h - 8, fill=color, outline=color)
            c.create_text(x + 15, h - 13, text=text, fill=pal["muted"], font=ui_font(8), anchor="w")
        c.create_text(w - 10, h - 13, text="значки можна перетягувати мишею", fill=pal["muted"],
                      font=ui_font(8), anchor="e")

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
        self._save_positions()
        self.redraw()

    # ------------------------------------------------------------ події мишею

    def _hit(self, ex, ey):
        for nid, x, y, radius in reversed(self._hits):      # останні намальовані — зверху
            if (ex - x) ** 2 + (ey - y) ** 2 <= radius ** 2:
                return nid, x, y
        return None

    def _on_press(self, event):
        hit = self._hit(event.x, event.y)
        if hit is None:
            self._drag = None
            self.selected = None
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
