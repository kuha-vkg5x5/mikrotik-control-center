"""Панель «Інтернет» для вкладки Моніторинг і вікно «Інтернет і логи» (перепади + журнал роутера)."""
import threading
import time
import tkinter as tk

import customtkinter as ctk

import internet_status as inet
import router_logs as rl
from banner import GradientBanner
from fonts import mono_font, ui_font
from ui_apply import restyle
from ui_theme import BAD, DARK, GOOD, LIGHT, accent_pair, get_accent, mix
from win_memory import start_size, track

DOT = "●"
UNKNOWN = "#8E8EA0"
WARN = "#F5A623"
LEVEL_COLORS = {"error": "#FF5555", "warn": WARN}


def _pair(key):
    return (LIGHT[key], DARK[key])


LEVEL_LINE = {2: GOOD, 1: WARN, 0: BAD}
LEVEL_NAMES = {2: "є", 1: "просадка", 0: "немає"}
NEON = {2: "#2BFF88", 1: "#FFD60A", 0: "#FF3B5C"}      # неонові лінії графіка: зелена / жовта / червона
NEON_LIGHT = {2: "#0FAE5A", 1: "#D49A00", 0: "#E0234A"}  # на світлому фоні — насиченіші, щоб їх було видно


def quality_shares(samples, t0, t1, buckets):
    """Ділить час на відрізки й рахує частку перевірок «є / просадка / немає» в кожному (0..1).

    Повертає [(час середини, {2: частка, 1: частка, 0: частка}), ...]; порожні відрізки пропускаються.
    Чиста функція (її перевіряють тести)."""
    buckets = max(1, int(buckets))
    span = max(1e-9, t1 - t0)
    counts = [{2: 0, 1: 0, 0: 0} for _ in range(buckets)]
    for t, q in samples:
        if t0 <= t <= t1 and q in (0, 1, 2):
            i = min(buckets - 1, int((t - t0) / span * buckets))
            counts[i][q] += 1
    out = []
    for i, c in enumerate(counts):
        n = sum(c.values())
        if n:
            out.append((t0 + span * (i + 0.5) / buckets, {q: c[q] / n for q in (2, 1, 0)}))
    return out


def chart_points(samples, t0, t1, width, top, bottom):
    """Перетворює вибірки (час, якість 0/1/2) у точки малювання. Чиста функція (її перевіряють тести).

    Повертає список (x, y, рівень). Якість 2 малюється зверху, 1 — посередині, 0 — знизу."""
    span = max(1.0, t1 - t0)
    ys = {2: top, 1: (top + bottom) / 2, 0: bottom}
    return [(round((t - t0) / span * width, 1), ys[q], q) for t, q in samples if t0 <= t <= t1 and q in ys]


def smooth_curve(x0, y0, x1, y1, steps=12):
    """Плавний перехід між рівнями (S-крива smoothstep) замість прямого кута. Чиста функція."""
    pts = []
    for i in range(steps + 1):
        t = i / steps
        k = t * t * (3 - 2 * t)
        pts.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * k))
    return pts


class AvailabilityChart(tk.Canvas):
    """Графік наявності інтернету: зелена лінія — є, помаранчева — просадка, червона — немає."""

    def __init__(self, master, height=74):
        super().__init__(master, height=height, highlightthickness=0, bd=0)
        self.samples = []
        self.bind("<Configure>", lambda e: self.redraw())

    def set_samples(self, samples):
        self.samples = list(samples)
        self.redraw()

    def redraw(self):
        """Неоновий графік: три плавні лінії — частка часу з інтернетом (зелена), просадкою (жовта), без нього (червона)."""
        w, h = self.winfo_width(), self.winfo_height()
        if w < 120 or h < 30:
            return
        mode = ctk.get_appearance_mode()
        pal = DARK if str(mode).lower() == "dark" else LIGHT
        bg = pal["surface"]
        neon = NEON if pal is DARK else NEON_LIGHT
        self.delete("all")
        self.configure(bg=bg)
        left, right, top, bottom = 74, 12, 26, h - 20
        width, height = w - left - right, bottom - top
        for frac in (0, 0.25, 0.5, 0.75, 1):                       # сітка у стилі «кіберпанк»
            y = bottom - frac * height
            self.create_line(left, y, left + width, y, fill=mix(bg, pal["muted"], 0.18))
            self.create_text(left - 8, y, text=f"{int(frac * 100)}%", anchor="e", fill=pal["muted"], font=ui_font(8))
        for k in range(1, 8):
            x = left + width * k / 8
            self.create_line(x, top, x, bottom, fill=mix(bg, pal["muted"], 0.10))
        if not self.samples:
            self.create_text(left + width / 2, (top + bottom) / 2,
                             text="Графік з'явиться після перших перевірок (кожні кілька секунд)",
                             fill=pal["muted"], font=ui_font(10))
            return
        t1 = self.samples[-1][0]
        t0 = min(self.samples[0][0], t1 - 60)
        buckets = max(2, min(48, width // 22, len(self.samples)))
        shares = quality_shares(self.samples, t0, t1, buckets)
        span = max(1e-9, t1 - t0)
        for q in (0, 1, 2):                                        # зелена малюється останньою — зверху
            color = neon[q]
            pts = [(left + (t - t0) / span * width, bottom - sh[q] * height) for t, sh in shares]
            if len(pts) == 1:
                pts = [(left, pts[0][1]), (left + width, pts[0][1])]
            flat = [c for p in pts for c in p]
            for glow_w, amount in ((10, 0.12), (6, 0.25)):           # світіння: широкі «тьмяні» лінії під яскравою
                self.create_line(*flat, fill=mix(bg, color, amount), width=glow_w, smooth=True,
                                 capstyle="round", joinstyle="round")
            self.create_line(*flat, fill=color, width=2, smooth=True, capstyle="round", joinstyle="round")
            x, y = pts[-1]
            self.create_oval(x - 3, y - 3, x + 3, y + 3, fill=color, outline="")
        rx = left + width                                          # легенда над графіком, справа
        for q in (0, 1, 2):
            tid = self.create_text(rx, 9, text=LEVEL_NAMES[q], anchor="e", fill=neon[q], font=ui_font(9))
            x1 = self.bbox(tid)[0]
            self.create_line(x1 - 20, 9, x1 - 5, 9, fill=neon[q], width=3, capstyle="round")
            rx = x1 - 32
        span_s = int(t1 - t0)
        label = f"{span_s // 3600} год {span_s % 3600 // 60} хв" if span_s >= 3600 else f"{max(1, span_s // 60)} хв"
        self.create_text(left, h - 8, text=f"← {label} тому", anchor="w", fill=pal["muted"], font=ui_font(9))
        self.create_text(left + width, h - 8, text="зараз", anchor="e", fill=pal["muted"], font=ui_font(9))


class InternetPanel(ctk.CTkFrame):
    """Панель «Інтернет»: індикатор, статус, активні WAN (багато місця) і графік наявності інтернету."""

    def __init__(self, master, on_open, on_refresh=None):
        super().__init__(master, corner_radius=18, fg_color=_pair("surface"))
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x")
        self.dot = ctk.CTkLabel(head, text=DOT, font=ui_font(26, "bold"), text_color=UNKNOWN, width=34)
        self.dot.pack(side="left", padx=(14, 4), pady=(8, 2))
        text = ctk.CTkFrame(head, fg_color="transparent")
        text.pack(side="left", fill="x", expand=True, pady=(8, 2))
        self.main = ctk.CTkLabel(text, text="", font=ui_font(15, "bold"), anchor="w")
        self.main.pack(fill="x")
        self.extra = ctk.CTkLabel(text, text="", font=ui_font(12), anchor="w", text_color=_pair("muted"))
        self.extra.pack(fill="x")
        self.open_btn = ctk.CTkButton(head, text="Історія й логи", width=130, command=on_open)
        self.open_btn.pack(side="right", padx=(4, 14))
        self.refresh_btn = ctk.CTkButton(head, text="Перевірити зараз", width=150, command=on_refresh or (lambda: None))
        self.refresh_btn.pack(side="right", padx=4)
        self.wan = ctk.CTkLabel(self, text="", font=ui_font(13, "bold"), anchor="w", justify="left")
        self.wan.bind("<Configure>", lambda e: self.wan.configure(wraplength=max(200, e.width - 24)))
        self.chart = AvailabilityChart(self, height=140)
        self.chart.pack(fill="x", padx=14, pady=(2, 10))
        self.reset()

    def set_checking(self):
        """Показує, що перевірка йде (кнопка вимкнена, щоб не запускати кілька разів поспіль)."""
        self.extra.configure(text="Перевірка… (до 5 секунд)")
        self.refresh_btn.configure(state="disabled", text="Перевірка…")

    def done_checking(self):
        self.refresh_btn.configure(state="normal", text="Перевірити зараз")

    def reset(self):
        self.done_checking()
        self.set_status(None, {}, time.time())
        self.chart.set_samples([])

    def set_samples(self, samples):
        self.chart.set_samples(samples)

    def set_status(self, status, state, now):
        main, extra = inet.status_lines(status, state, now)
        color = UNKNOWN if status is None else GOOD if status["online"] else BAD
        self.dot.configure(text_color=color)
        self.main.configure(text=main)
        self.extra.configure(text=extra)
        wan = (status or {}).get("wan")
        if wan:
            self.wan.configure(text=wan["text"], text_color=WARN if wan["level"] == "warn" else GOOD)
            self.wan.pack(fill="x", padx=(52, 14), pady=(0, 2), before=self.chart)
        else:
            self.wan.pack_forget()


class InternetDialog(ctk.CTkToplevel):
    """Дві сторінки: «Перепади» (з історії програми) і «Логи роутера» (/log з фільтрами та пошуком).

    get_state() -> стан internet_status; load_logs() -> список записів router_logs.normalize
    (викликається у фоновому потоці).
    """

    def __init__(self, parent, get_state, load_logs, get_details=lambda: [], memory=None):
        super().__init__(parent)
        self.title("Інтернет і логи")
        self.geometry("860x600")
        self.minsize(640, 420)
        self.configure(fg_color=_pair("bg"))
        self.transient(parent)
        self._get_state, self._load_logs, self._get_details = get_state, load_logs, get_details
        self._mem = memory
        self._logs, self._loading = [], False

        card = ctk.CTkFrame(self, corner_radius=24, fg_color=_pair("surface"))
        card.pack(fill="both", expand=True, padx=12, pady=12)
        self.banner = GradientBanner(card, "Інтернет і логи", "◉", subtitle="Перепади зв'язку та журнал роутера")
        self.banner.pack(fill="x", padx=12, pady=(12, 8))
        self.page = ctk.CTkSegmentedButton(card, values=["Перепади", "Логи роутера", "Діагностика"], command=self._show_page)
        self.page.set("Перепади")
        self.page.pack(anchor="w", padx=16, pady=(0, 6))

        self.body = ctk.CTkFrame(card, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self._build_outages()
        self._build_logs()
        self._build_diag()
        self.restyle()
        self._render_outages()
        self._show_page("Перепади")
        self.bind("<Escape>", lambda e: self.destroy())
        self.after(10, self._place, parent)

    # --- побудова ---
    def _build_outages(self):
        self.out_frame = ctk.CTkFrame(self.body, fg_color="transparent")
        self.out_summary = ctk.CTkLabel(self.out_frame, text="", font=ui_font(13), anchor="w")
        self.out_summary.pack(fill="x", padx=6, pady=(2, 4))
        self.out_box = ctk.CTkTextbox(self.out_frame, font=mono_font(12), wrap="none")
        self.out_box.pack(fill="both", expand=True, padx=4)
        self.out_box._textbox.tag_config("down", foreground=BAD)
        self.out_box._textbox.tag_config("up", foreground=GOOD)
        self.out_note = ctk.CTkLabel(
            self.out_frame, font=ui_font(11), text_color=_pair("muted"), anchor="w", justify="left", wraplength=780,
            text="Перепади записуються, поки програма запущена й підключена до роутера. "
                 "Що було, коли програма вимкнена, дивіться в «Логи роутера».")
        self.out_note.pack(fill="x", padx=6, pady=(4, 0))

    def _build_diag(self):
        self.diag_frame = ctk.CTkFrame(self.body, fg_color="transparent")
        ctk.CTkLabel(self.diag_frame, anchor="w", font=ui_font(12), text_color=_pair("muted"), wraplength=780,
                     justify="left", text="Що відповів роутер під час останньої перевірки. Текст можна виділити й "
                     "скопіювати (Ctrl+C).").pack(fill="x", padx=6, pady=(0, 4))
        self.diag_box = ctk.CTkTextbox(self.diag_frame, font=mono_font(12), wrap="word")
        self.diag_box.pack(fill="both", expand=True, padx=4)

    def _render_diag(self):
        lines = self._get_details()
        self.diag_box.delete("1.0", "end")
        self.diag_box.insert("end", "\n\n".join(lines) if lines else
                             "Ще немає даних. Підключіться до роутера й натисніть «Перевірити зараз».")

    def _build_logs(self):
        self.log_frame = ctk.CTkFrame(self.body, fg_color="transparent")
        bar = ctk.CTkFrame(self.log_frame, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 4))
        self.filter_menu = ctk.CTkOptionMenu(bar, values=list(rl.FILTERS), width=210, command=lambda v: self._render_logs())
        self.filter_menu.set("Інтернет / WAN")
        self.filter_menu.pack(side="left", padx=4)
        self.search = ctk.CTkEntry(bar, placeholder_text="Пошук у тексті…", width=200)
        self.search.pack(side="left", padx=4)
        self.search.bind("<KeyRelease>", lambda e: self._render_logs())
        self.refresh_btn = ctk.CTkButton(bar, text="Оновити", width=100, command=self.reload_logs)
        self.refresh_btn.pack(side="right", padx=4)
        self.count_lbl = ctk.CTkLabel(bar, text="", font=ui_font(12), text_color=_pair("muted"))
        self.count_lbl.pack(side="right", padx=8)
        self.log_box = ctk.CTkTextbox(self.log_frame, font=mono_font(11), wrap="none")
        self.log_box.pack(fill="both", expand=True, padx=4)
        for level, color in LEVEL_COLORS.items():
            self.log_box._textbox.tag_config(level, foreground=color)

    # --- сторінки ---
    def _show_page(self, name):
        self.out_frame.pack_forget()
        self.log_frame.pack_forget()
        self.diag_frame.pack_forget()
        if name == "Діагностика":
            self._render_diag()
            self.diag_frame.pack(fill="both", expand=True)
        elif name == "Перепади":
            self._render_outages()
            self.out_frame.pack(fill="both", expand=True)
        else:
            self.log_frame.pack(fill="both", expand=True)
            if not self._logs and not self._loading:
                self.reload_logs()

    def _render_outages(self):
        state = self._get_state()
        now = time.time()
        events = state.get("events", [])
        s = inet.period_summary(events, now)
        last = inet.format_ts(state["last_ok"]) if state.get("last_ok") else "програма ще не бачила інтернет"
        self.out_summary.configure(
            text=f"Востаннє інтернет був: {last}   ·   За 24 год: {s['count']} перепад(ів), "
                 f"разом {inet.format_duration(s['seconds'])}")
        box = self.out_box
        box.delete("1.0", "end")
        items = inet.outages(events, now)
        if not items:
            box.insert("end", "Перепадів ще не зафіксовано.\n")
            return
        box.insert("end", f"{'Початок':<21}{'Кінець':<21}Тривалість\n")
        for o in items:
            box.insert("end", DOT + " ", "down" if o["end"] is None else "up")
            end = inet.format_ts(o["end"]) if o["end"] else "триває зараз"
            box.insert("end", f"{inet.format_ts(o['start']):<19} {end:<19} {inet.format_duration(o['seconds'])}\n")

    def reload_logs(self):
        if self._loading:
            return
        self._loading = True
        self.count_lbl.configure(text="Завантаження…")
        threading.Thread(target=self._fetch, daemon=True).start()

    def _fetch(self):
        try:
            logs, err = self._load_logs(), None
        except Exception as e:                      # роутер недоступний тощо
            logs, err = [], str(e)
        try:
            self.after(0, lambda: self._logs_loaded(logs, err))
        except Exception:
            pass                                   # вікно вже закрили

    def _logs_loaded(self, logs, err):
        self._loading = False
        if not self.winfo_exists():
            return
        self._logs = logs
        self._render_logs(err)

    def _render_logs(self, err=None):
        box = self.log_box
        box.delete("1.0", "end")
        if err:
            self.count_lbl.configure(text="")
            box.insert("end", f"Не вдалося отримати журнал: {err}\n")
            return
        rows = rl.filter_logs(self._logs, self.filter_menu.get(), self.search.get())
        self.count_lbl.configure(text=f"Показано {len(rows)} з {len(self._logs)}")
        if not rows:
            box.insert("end", "Записів немає. Спробуйте інший фільтр або підключіться до роутера.\n")
            return
        for e in reversed(rows):                    # нові записи вгорі
            box.insert("end", rl.format_line(e) + "\n", e["level"] if e["level"] != "info" else ())
        box.see("1.0")

    def restyle(self):
        accent = get_accent()
        hover = accent_pair("Custom", accent)[1]
        restyle(self, accent, hover)
        self.refresh_btn.configure(fg_color=accent, hover_color=hover)
        self.banner.redraw()

    def _place(self, parent):
        try:
            w, h = start_size(self, self._mem, "internet", (860, 600))
            x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
            y = parent.winfo_rooty() + 40
            self.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
            self.lift()
            self.focus_force()
            track(self, self._mem, "internet")
        except Exception:
            pass
