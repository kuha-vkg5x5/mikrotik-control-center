"""Панель графіка в стилі «середнє + діапазон»: лінія середнього поверх сірих стовпчиків мін–макс."""
import tkinter as tk

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from chart_data import average, bucketize, format_value, nice_ceiling, time_labels
from ui_theme import get_accent, palette
import matplotlib
from fonts import UI_FONT, ui_font

matplotlib.rcParams["font.family"] = "serif"
matplotlib.rcParams["font.serif"] = [UI_FONT, "DejaVu Serif"]

BUCKETS = 36


class ChartPanel(ctk.CTkFrame):
    """series: список словників {key, label, unit, color, band}. band=True — малювати стовпчики діапазону."""

    def __init__(self, master, title, series, fixed_max=None, height=1.4):
        super().__init__(master, fg_color="transparent")
        self.series = series
        self.fixed_max = fixed_max
        self.title = title
        self.fig = Figure(figsize=(8.8, height), dpi=100)
        self.ax = self.fig.add_subplot(111)
        self.fig.subplots_adjust(left=0.01, right=0.99, top=0.88, bottom=0.24)
        self.canvas = FigureCanvasTkAgg(self.fig, master=self)
        self.canvas.get_tk_widget().configure(height=int(height * 100), width=600)
        self.canvas.get_tk_widget().pack(fill="x")
        self.legend = ctk.CTkFrame(self, fg_color="transparent")
        self.legend.pack(fill="x", padx=6, pady=(0, 2))
        self.value_labels = {}
        self._markers = []
        for i, s in enumerate(series):
            cell = ctk.CTkFrame(self.legend, fg_color="transparent")
            cell.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 14, 0))
            self.legend.columnconfigure(i, weight=1, uniform="legend")
            marker = ctk.CTkLabel(cell, text="▬", text_color=self._color(s), font=ui_font(14, "bold"), width=18)
            marker.pack(side="left")
            self._markers.append(marker)
            ctk.CTkLabel(cell, text=f"Avg. {s['label']}", font=ui_font(12), text_color="#8E8EA0").pack(side="left")
            val = ctk.CTkLabel(cell, text="-", font=ui_font(13, "bold"))
            val.pack(side="right")
            dots = tk.Canvas(cell, height=12, highlightthickness=0, bd=0)
            dots.pack(side="left", fill="x", expand=True, padx=8)
            dots.bind("<Configure>", lambda e, c=dots: self._draw_dots(c))
            self.value_labels[s["key"]] = (val, dots)

    @staticmethod
    def _color(series):
        return get_accent() if series["color"] == "accent" else series["color"]

    def set_accent(self):
        """Оновлює кольори маркерів і пунктирних ліній (після зміни акценту чи теми)."""
        for s, marker in zip(self.series, self._markers):
            marker.configure(text_color=self._color(s))
        for _val, dots in self.value_labels.values():
            self._draw_dots(dots)

    def _draw_dots(self, canvas):
        pal = palette(ctk.get_appearance_mode())
        canvas.configure(bg=pal["surface"])
        canvas.delete("all")
        canvas.create_line(0, 6, canvas.winfo_width(), 6, fill=pal["border"], dash=(1, 4))

    def update_data(self, timestamps, data):
        """timestamps: список секунд; data: {key: список значень тієї ж довжини}."""
        pal = palette(ctk.get_appearance_mode())
        self.set_accent()
        self.fig.patch.set_facecolor(pal["surface"])
        ax = self.ax
        ax.clear()
        ax.set_facecolor(pal["surface"])
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.tick_params(left=False, labelleft=False, bottom=False, colors=pal["muted"], labelsize=8)
        if not timestamps:
            ax.text(0.5, 0.5, "Немає даних. Підключіться й запустіть графіки.", transform=ax.transAxes,
                    ha="center", va="center", color=pal["muted"], fontsize=9)
            ax.set_xticks([])
            self.canvas.draw_idle()
            return
        top_vals = []
        n = 0
        for s in self.series:
            buckets = bucketize(data[s["key"]], BUCKETS)
            n = len(buckets)
            xs = list(range(n))
            if s.get("band"):
                ax.bar(xs, [hi - lo + 0.0001 for lo, _, hi in buckets], bottom=[lo for lo, _, _ in buckets],
                       width=0.45, color="#D9DDEB" if ctk.get_appearance_mode().lower() == "light" else "#454A63",
                       zorder=1)
            ax.plot(xs, [avg for _, avg, _ in buckets], color=self._color(s), linewidth=2.2, zorder=3,
                    solid_capstyle="round")
            top_vals.append(max(hi for _, _, hi in buckets))
            val, _ = self.value_labels[s["key"]]
            val.configure(text=format_value(average(data[s["key"]]), s["unit"]))
        ymax = self.fixed_max or nice_ceiling(max(top_vals) * 1.1)
        ax.set_ylim(0, ymax)
        ax.set_xlim(-0.8, max(n, 2) - 0.2)
        ax.axhline(ymax, color=pal["grid"], linestyle=(0, (2, 4)), linewidth=0.8, zorder=0)
        unit = self.series[0]["unit"]
        ax.text(1.0, 1.0, format_value(ymax, unit), transform=ax.transAxes, ha="right", va="bottom",
                color=pal["muted"], fontsize=8)
        labels = time_labels(timestamps, 4)
        # позиції підписів переводимо з індексів вибірки у позиції стовпчиків
        total = len(timestamps)
        ax.set_xticks([min(i * n / max(total, 1), n - 1) for i, _ in labels])
        ax.set_xticklabels([t for _, t in labels])
        tick_labels = ax.get_xticklabels()
        if len(tick_labels) > 1:           # крайні підписи притискаємо до країв, щоб не обрізались
            tick_labels[0].set_ha("left")
            tick_labels[-1].set_ha("right")
        self.canvas.draw_idle()
