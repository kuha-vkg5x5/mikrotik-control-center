"""Вікно з результатами пінгу (один клієнт або список); пінг виконується у фоновому потоці."""
import threading

import customtkinter as ctk

import ping_tool as pt
from banner import GradientBanner
from fonts import mono_font, ui_font
from ui_apply import restyle
from ui_theme import BAD, DARK, GOOD, LIGHT, accent_pair, get_accent
from win_memory import start_size, track

WARN = "#F5A623"
TAG_COLORS = {"good": GOOD, "warn": WARN, "bad": BAD}


def _pair(key):
    return (LIGHT[key], DARK[key])


class PingDialog(ctk.CTkToplevel):
    """targets: [{'host','label'}]; run(host) -> результат parse_ping_result (викликається у потоці)."""

    def __init__(self, parent, title, targets, run, memory=None):
        super().__init__(parent)
        self.title("Пінг")
        self.geometry("700x520")
        self.minsize(520, 340)
        self.configure(fg_color=_pair("bg"))
        self.transient(parent)
        self.targets, self._run = targets, run
        self._mem = memory
        self._busy, self._stop = False, False

        card = ctk.CTkFrame(self, corner_radius=24, fg_color=_pair("surface"))
        card.pack(fill="both", expand=True, padx=12, pady=12)
        self.banner = GradientBanner(card, title, "⇄", subtitle="Пінг виконує роутер")
        self.banner.pack(fill="x", padx=12, pady=(12, 8))
        self.summary = ctk.CTkLabel(card, text="", font=ui_font(13), anchor="w")
        self.summary.pack(fill="x", padx=18)
        self.box = ctk.CTkTextbox(card, font=mono_font(12), wrap="none")
        self.box.pack(fill="both", expand=True, padx=14, pady=(6, 8))
        for tag, color in TAG_COLORS.items():
            self.box._textbox.tag_config(tag, foreground=color)
        bar = ctk.CTkFrame(card, fg_color="transparent")
        bar.pack(fill="x", padx=14, pady=(0, 14))
        self.again_btn = ctk.CTkButton(bar, text="Повторити", width=110, command=self.start)
        self.again_btn.pack(side="left")
        self.close_btn = ctk.CTkButton(bar, text="Закрити", width=100, command=self.close)
        self.close_btn.pack(side="right")
        self.restyle()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: self.close())
        self.after(10, self._place, parent)
        self.start()

    def start(self):
        if self._busy:
            return
        self._busy, self._stop = True, False
        self._done_count = self._ok_count = 0
        self.box.delete("1.0", "end")
        self.again_btn.configure(state="disabled")
        self.summary.configure(text=f"Пінгуємо… 0 з {len(self.targets)}")
        threading.Thread(target=self._work, daemon=True).start()

    def _post(self, func):
        try:
            self.after(0, func)
        except Exception:
            pass                                 # вікно вже закрито

    def _work(self):
        for target in list(self.targets):
            if self._stop:
                break
            try:
                res = self._run(target["host"])
            except Exception as e:
                res = pt.parse_ping_result(None, error=e)
            self._post(lambda t=target, r=res: self._show(t, r))
        self._post(self._finish)

    def _show(self, target, res):
        if not self.winfo_exists():
            return
        tag, text = pt.format_result(target, res)
        self._done_count += 1
        self._ok_count += res["received"] > 0
        self.box.insert("end", "● ", tag)
        self.box.insert("end", text + "\n\n")
        self.box.see("end")
        self.summary.configure(text=f"Пінгуємо… {self._done_count} з {len(self.targets)}")

    def _finish(self):
        self._busy = False
        if not self.winfo_exists():
            return
        total = len(self.targets)
        self.summary.configure(text=f"Готово: відповіли {self._ok_count} з {total}")
        self.again_btn.configure(state="normal")

    def restyle(self):
        accent = get_accent()
        hover = accent_pair("Custom", accent)[1]
        restyle(self, accent, hover)
        for b in (self.again_btn, self.close_btn):
            b.configure(fg_color=accent, hover_color=hover)
        self.banner.redraw()

    def close(self):
        self._stop = True
        self.destroy()

    def _place(self, parent):
        try:
            w, h = start_size(self, self._mem, "ping", (700, 520))
            x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
            y = parent.winfo_rooty() + 60
            self.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
            self.lift()
            self.focus_force()
            track(self, self._mem, "ping")
        except Exception:
            pass
