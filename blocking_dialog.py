"""Окреме віконце «Блокування» (відкривається зі сторінки «Аналітика»): обхід DNS, логування, address-list'и."""
import threading

import customtkinter as ctk

from banner import GradientBanner
from fonts import ui_font
from ui_apply import restyle
from ui_theme import BAD, DARK, GOOD, LIGHT, ORANGE, accent_pair, get_accent
from win_memory import start_size, track

STYLE_COLORS = {"ok": GOOD, "warn": ORANGE, "bad": BAD}


def _pair(key):
    return (LIGHT[key], DARK[key])


class BlockingDialog(ctk.CTkToplevel):
    """fetch() -> список рядків (стиль, текст), викликається у фоновому потоці; memory — SizeMemory."""

    def __init__(self, parent, fetch, memory=None):
        super().__init__(parent)
        self.title("Блокування: DNS, логи, address-list")
        self.geometry("820x640")
        self.minsize(560, 380)
        self.configure(fg_color=_pair("bg"))
        self.transient(parent)
        self._fetch, self._mem = fetch, memory
        card = ctk.CTkFrame(self, corner_radius=24, fg_color=_pair("surface"))
        card.pack(fill="both", expand=True, padx=12, pady=12)
        self.banner = GradientBanner(card, "Блокування", "⛔", subtitle="Обхід DNS, логування заблокованого, address-list")
        self.banner.pack(fill="x", padx=12, pady=(12, 8))
        bar = ctk.CTkFrame(card, fg_color="transparent")
        bar.pack(side="bottom", fill="x", padx=14, pady=(0, 14))
        self.refresh_btn = ctk.CTkButton(bar, text="Оновити", width=110, command=self.refresh)
        self.refresh_btn.pack(side="left")
        self.close_btn = ctk.CTkButton(bar, text="Закрити", width=100, command=self.destroy)
        self.close_btn.pack(side="right")
        self.box = ctk.CTkTextbox(card, font=ui_font(12), wrap="word", state="disabled")
        self.box.pack(fill="both", expand=True, padx=14, pady=(0, 8))
        self.restyle()
        self.bind("<Escape>", lambda e: self.destroy())
        self.after(10, self._place, parent)
        self.refresh()

    def restyle(self):
        accent = get_accent()
        hover = accent_pair("Custom", accent)[1]
        restyle(self, accent, hover)
        self.refresh_btn.configure(fg_color=accent, hover_color=hover)
        self.close_btn.configure(fg_color=accent, hover_color=hover)
        tb = self.box._textbox
        tb.tag_config("head", foreground=accent)
        for tag, color in STYLE_COLORS.items():
            tb.tag_config(tag, foreground=color)
        self.banner.redraw()

    def set_lines(self, lines):
        self.box.configure(state="normal")
        self.box.delete("1.0", "end")
        for style, text in lines:
            self.box._textbox.insert("end", text + "\n", style if style in ("head", *STYLE_COLORS) else ())
        self.box.configure(state="disabled")

    def refresh(self):
        self.refresh_btn.configure(state="disabled", text="Читаю...")
        self.set_lines([("text", "Читаю дані роутера...")])
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self):
        try:
            lines = self._fetch()
        except Exception as e:
            lines = [("bad", f"Не вдалося прочитати дані роутера: {e}")]
        try:
            self.after(0, lambda: self._done(lines))
        except Exception:
            pass                                                  # вікно закрили, поки читали

    def _done(self, lines):
        try:
            self.set_lines(lines)
            self.refresh_btn.configure(state="normal", text="Оновити")
        except Exception:
            pass

    def _place(self, parent):
        try:
            w, h = start_size(self, self._mem, "blocking", (820, 640))
            x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
            y = parent.winfo_rooty() + 40
            self.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
            self.lift()
            self.focus_force()
            track(self, self._mem, "blocking")
        except Exception:
            pass
