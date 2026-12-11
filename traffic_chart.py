"""Стовпчастий графік споживання трафіку: прийнято (RX) і відправлено (TX) складені в один стовпчик."""
import customtkinter as ctk
import matplotlib
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

import traffic_usage as tu
from chart_data import nice_ceiling
from fonts import UI_FONT, ui_font
from ui_theme import CYAN, get_accent, palette

matplotlib.rcParams["font.family"] = "serif"
matplotlib.rcParams["font.serif"] = [UI_FONT, "DejaVu Serif"]


class TrafficChart(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, fg_color="transparent")
        self.fig = Figure(figsize=(8.8, 3.0), dpi=100)
        self.ax = self.fig.add_subplot(111)
        self.fig.subplots_adjust(left=0.07, right=0.99, top=0.93, bottom=0.2)
        legend = ctk.CTkFrame(self, fg_color="transparent")
        legend.pack(side="bottom", fill="x", padx=6, pady=(0, 2))
        self.canvas = FigureCanvasTkAgg(self.fig, master=self)
        self.canvas.get_tk_widget().pack(side="top", fill="both", expand=True)
        self.rx_dot = ctk.CTkLabel(legend, text="■", font=ui_font(14, "bold"), width=16)
        self.rx_dot.pack(side="left")
        self.rx_lbl = ctk.CTkLabel(legend, text="Прийнято ↓ -", font=ui_font(13))
        self.rx_lbl.pack(side="left", padx=(0, 18))
        self.tx_dot = ctk.CTkLabel(legend, text="■", font=ui_font(14, "bold"), width=16, text_color=CYAN)
        self.tx_dot.pack(side="left")
        self.tx_lbl = ctk.CTkLabel(legend, text="Відправлено ↑ -", font=ui_font(13))
        self.tx_lbl.pack(side="left", padx=(0, 18))
        self.sum_lbl = ctk.CTkLabel(legend, text="", font=ui_font(13, "bold"))
        self.sum_lbl.pack(side="right")
        self._last = ([], "")
        self._sig = None          # підпис останнього малюнка: без змін даних/теми графік не перемальовується

    def update_data(self, items, empty_text="Немає даних. Підключіться до роутера."):
        """items — tu.buckets(...)."""
        self._last = (items, empty_text)
        accent = get_accent()
        sig = (tuple((b["label"], b["rx"], b["tx"]) for b in items), empty_text, accent, ctk.get_appearance_mode())
        if sig == self._sig:
            return
        self._sig = sig
        pal = palette(ctk.get_appearance_mode())
        self.rx_dot.configure(text_color=accent)
        self.fig.patch.set_facecolor(pal["surface"])
        ax = self.ax
        ax.clear()
        ax.set_facecolor(pal["surface"])
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.tick_params(length=0, colors=pal["muted"], labelsize=8)
        rx_total, tx_total = tu.totals(items)
        self.rx_lbl.configure(text=f"Прийнято ↓ {tu.format_size(rx_total)}")
        self.tx_lbl.configure(text=f"Відправлено ↑ {tu.format_size(tx_total)}")
        self.sum_lbl.configure(text=f"Разом: {tu.format_size(rx_total + tx_total)}")
        if not items or rx_total + tx_total == 0:
            ax.text(0.5, 0.5, empty_text if not items else "За цей період даних ще немає. Дані накопичуються, "
                    "поки програма підключена до роутера.", transform=ax.transAxes, ha="center", va="center",
                    color=pal["muted"], fontsize=9, wrap=True)
            ax.set_xticks([])
            ax.set_yticks([])
            self.canvas.draw_idle()
            return
        peak = max(b["rx"] + b["tx"] for b in items)
        unit, div = tu.axis_unit(peak)
        top = nice_ceiling(peak / div * 1.1, 0.1)
        xs = list(range(len(items)))
        rx = [b["rx"] / div for b in items]
        tx = [b["tx"] / div for b in items]
        ax.bar(xs, rx, width=0.62, color=accent, zorder=3, label="Прийнято")
        ax.bar(xs, tx, width=0.62, bottom=rx, color=CYAN, zorder=3, label="Відправлено")
        ax.set_ylim(0, top)
        ax.set_xlim(-0.7, len(items) - 0.3)
        ticks = [top * i / 4 for i in range(5)]
        ax.set_yticks(ticks)
        ax.set_yticklabels([("%g" % round(t, 2)) + (" " + unit if i == 4 else "") for i, t in enumerate(ticks)])
        for t in ticks[1:]:
            ax.axhline(t, color=pal["grid"], linestyle=(0, (2, 4)), linewidth=0.8, zorder=0)
        step = max(1, len(items) // 12 + (1 if len(items) > 12 and len(items) % 12 else 0)) if len(items) > 12 else 1
        ax.set_xticks(xs[::step])
        ax.set_xticklabels([b["label"] for b in items][::step])
        self.canvas.draw_idle()

    def redraw(self):
        """Перемальовує після зміни теми/акценту."""
        self._sig = None
        self.update_data(*self._last)
