"""Віджет «Топологія»: малюнок мережі, панель деталей вибраного пристрою та стрічка подій."""
import time
import tkinter as tk

import customtkinter as ctk

from netmodel import (build_topology, device_label, diff_devices, event_tag,
                      format_device_details)
from topology_layout import layout_topology
from stat_cards import StatRow
from ui_theme import DARK as _D, LIGHT as _L, get_accent, mix

ONLINE = "#2ECC71"
OFFLINE = "#E74C3C"
WARN = "#FF9F1C"
ROUTER = "#6C5CE7"
PORT_COLORS = {"wifi": "#E8590C", "ethernet": "#6C757D", "other": "#6C757D"}

PALETTES = {name: {"bg": p["surface2"], "edge": mix(p["border"], p["muted"], 0.35), "text": p["text"],
                   "node": p["surface"], "muted": p["muted"]}
            for name, p in (("dark", _D), ("light", _L))}
MAX_EVENT_LINES = 200
HINT = "Немає даних. Підключіться до роутера й натисніть «Оновити зараз»."


class TopologyView(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, fg_color="transparent")
        self._prev = None            # попередній знімок для пошуку подій
        self.topology = None
        self.layout = None
        self.devices = {}            # key -> пристрій
        self.selected = None         # key вибраного пристрою
        self._hits = []              # (id, x, y, радіус) для кліків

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
        self.details = ctk.CTkTextbox(side, font=("Consolas", 12), wrap="word")
        self.details.pack(fill="both", expand=True, pady=(0, 5))
        self.events = ctk.CTkTextbox(side, height=125, font=("Consolas", 11), wrap="word")
        self.events.pack(fill="x")
        for tag, color in (("good", ONLINE), ("bad", OFFLINE), ("warn", WARN)):
            self.events.tag_config(tag, foreground=color)
        self._set_text(self.events, "Журнал подій: тут з'являтимуться підключення й відключення пристроїв.\n")
        self._set_text(self.details, "Клікніть по пристрою на схемі,\nщоб побачити деталі.")

        self.canvas.bind("<Configure>", lambda e: self.redraw())
        self.canvas.bind("<Button-1>", self._on_click)

    # ------------------------------------------------------------ дані

    def show_snapshot(self, snapshot):
        """Приймає знімок із MikroTikManager.get_network_snapshot() і оновлює все."""
        devices = snapshot["devices"]
        events = diff_devices(self._prev, devices)
        self._prev = devices
        self.devices = {d["key"]: d for d in devices}
        self.topology = build_topology(snapshot["router_name"], devices)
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
        self._set_text(self.details, "Клікніть по пристрою на схемі,\nщоб побачити деталі.")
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
            c.create_text(w / 2, h / 2, text=HINT, fill=pal["muted"], font=("Segoe UI", 12))
            return

        self.layout = layout_topology(self.topology, w, h)
        nodes, r = self.layout["nodes"], self.layout["node_r"]
        port_by_id = {f"port:{p['name']}": p for p in self.topology["ports"]}
        dev_by_id = {f"dev:{k}": d for k, d in self.devices.items()}

        for a, b in self.layout["edges"]:
            (x1, y1), (x2, y2) = nodes[a], nodes[b]
            dev = dev_by_id.get(b)
            if dev is not None and dev.get("state") != "ONLINE":
                c.create_line(x1, y1, x2, y2, fill=OFFLINE, dash=(3, 4), width=1)
            else:
                c.create_line(x1, y1, x2, y2, fill=pal["edge"], width=2)

        font_size = max(7, min(10, r // 2 + 1))
        # роутер
        rx, ry = nodes["router"]
        rr = int(r * 1.35)
        c.create_oval(rx - rr, ry - rr, rx + rr, ry + rr, fill=get_accent(), outline="#FFFFFF", width=2)
        c.create_text(rx, ry, text="GW", fill="#FFFFFF", font=("Segoe UI", max(9, rr // 2), "bold"))
        c.create_text(rx, ry + rr + 10, text=self.topology["router"][:22], fill=pal["text"], font=("Segoe UI", 9, "bold"))

        # порти
        pr = max(6, int(r * 0.55))
        for pid, port in port_by_id.items():
            x, y = nodes[pid]
            c.create_oval(x - pr, y - pr, x + pr, y + pr, fill=PORT_COLORS.get(port["kind"], "#6C757D"), outline=pal["bg"], width=2)
            c.create_text(x, y + pr + 9, text=f"{port['name']} ({port['online']}/{len(port['devices'])})",
                          fill=pal["muted"], font=("Segoe UI", 8))

        # пристрої
        for did, dev in dev_by_id.items():
            x, y = nodes[did]
            online = dev.get("state") == "ONLINE"
            color = ONLINE if online else OFFLINE
            selected = dev["key"] == self.selected
            if selected:
                c.create_oval(x - r - 5, y - r - 5, x + r + 5, y + r + 5, outline=pal["text"], width=2)
            c.create_oval(x - r, y - r, x + r, y + r, fill=pal["node"], outline=color, width=3)
            c.create_text(x, y, text=dev.get("short", "?"), fill=pal["text"], font=("Segoe UI", font_size, "bold"))
            c.create_text(x, y + r + 9, text=device_label(dev), fill=pal["text"] if online else pal["muted"], font=("Segoe UI", 8))
            self._hits.append((did, x, y, r + 4))

        # легенда
        for i, (color, text) in enumerate(((ONLINE, "онлайн"), (OFFLINE, "офлайн"))):
            x = 12 + i * 78
            c.create_oval(x, h - 18, x + 10, h - 8, fill=color, outline=color)
            c.create_text(x + 15, h - 13, text=text, fill=pal["muted"], font=("Segoe UI", 8), anchor="w")

    # ------------------------------------------------------------ події мишею

    def _on_click(self, event):
        hit = None
        for did, x, y, radius in self._hits:
            if (event.x - x) ** 2 + (event.y - y) ** 2 <= radius ** 2:
                hit = did[4:]
                break
        self.selected = hit
        self.redraw()
        self._show_details()

    # ------------------------------------------------------------ тексти

    def _show_details(self):
        if self.selected and self.selected in self.devices:
            self._set_text(self.details, format_device_details(self.devices[self.selected]))
        else:
            self._set_text(self.details, "Клікніть по пристрою на схемі,\nщоб побачити деталі.")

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
