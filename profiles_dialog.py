"""Вікно «Збережені пристрої»: список запам'ятованих підключень, видалення одного або всіх."""
import customtkinter as ctk

from banner import GradientBanner
from dialogs import confirm
from fonts import ui_font
from ui_apply import restyle
from ui_theme import BAD, DARK, GOOD, LIGHT, accent_pair, get_accent
from win_memory import start_size, track


def _pair(key):
    return (LIGHT[key], DARK[key])


def profile_label(p):
    return f"{p['host']} · {p['username']}"


class ProfilesDialog(ctk.CTkToplevel):
    """store — CredentialStore; on_change() викликається після будь-якого видалення."""

    def __init__(self, parent, store, on_change, memory=None):
        super().__init__(parent)
        self.title("Збережені пристрої")
        self.geometry("560x520")
        self.minsize(460, 360)
        self.configure(fg_color=_pair("bg"))
        self.transient(parent)
        self._store, self._on_change, self._parent = store, on_change, parent
        self._mem = memory

        card = ctk.CTkFrame(self, corner_radius=24, fg_color=_pair("surface"))
        card.pack(fill="both", expand=True, padx=12, pady=12)
        self.banner = GradientBanner(card, "Збережені пристрої", "🔑", subtitle="Логіни й паролі ваших роутерів")
        self.banner.pack(fill="x", padx=12, pady=(12, 8))
        note = ("Паролі зберігаються зашифрованими (Windows) і доступні лише вашому обліковому запису."
                if store.can_store_password else
                "Шифрування паролів тут недоступне: запам'ятовуються лише адреса й логін.")
        ctk.CTkLabel(card, text=note, font=ui_font(12), text_color=_pair("muted"), wraplength=480,
                     justify="left", anchor="w").pack(fill="x", padx=18, pady=(0, 6))
        self.list_frame = ctk.CTkScrollableFrame(card, fg_color=_pair("surface2"), corner_radius=16)
        self.list_frame.pack(fill="both", expand=True, padx=14, pady=(0, 8))
        bar = ctk.CTkFrame(card, fg_color="transparent")
        bar.pack(fill="x", padx=14, pady=(0, 14))
        self.clear_btn = ctk.CTkButton(bar, text="Видалити всі", width=130, fg_color=BAD, hover_color="#B52B27",
                                       command=self.delete_all)
        self.clear_btn.pack(side="left")
        self.close_btn = ctk.CTkButton(bar, text="Закрити", width=100, command=self.destroy)
        self.close_btn.pack(side="right")
        self.restyle()
        self.render()
        self.bind("<Escape>", lambda e: self.destroy())
        self.after(10, self._place, parent)

    def render(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        items = self._store.list()
        self.clear_btn.configure(state="normal" if items else "disabled")
        if not items:
            ctk.CTkLabel(self.list_frame, text="Збережених пристроїв немає.", font=ui_font(13),
                         text_color=_pair("muted")).pack(pady=24)
            return
        for p in items:
            row = ctk.CTkFrame(self.list_frame, fg_color="transparent")
            row.pack(fill="x", padx=4, pady=3)
            ctk.CTkLabel(row, text="●", text_color=GOOD if p["has_password"] else "#8E8EA0",
                         font=ui_font(16, "bold"), width=22).pack(side="left")
            text = ctk.CTkFrame(row, fg_color="transparent")
            text.pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(text, text=profile_label(p), font=ui_font(14, "bold"), anchor="w").pack(fill="x")
            ctk.CTkLabel(text, text="пароль збережено" if p["has_password"] else "лише логін, без пароля",
                         font=ui_font(11), text_color=_pair("muted"), anchor="w").pack(fill="x")
            ctk.CTkButton(row, text="Видалити", width=90, height=28, fg_color="#7A7A7A", hover_color="#5A5A5A",
                          command=lambda p=p: self.delete_one(p)).pack(side="right", padx=4)

    def delete_one(self, p):
        if confirm(self, "Видалити пристрій", f"Забути {profile_label(p)} разом із паролем?", ok_text="Видалити"):
            self._store.delete(p["host"], p["username"])
            self._changed()

    def delete_all(self):
        if confirm(self, "Видалити всі", "Забути ВСІ збережені пристрої, логіни й паролі? Це неможливо скасувати.",
                   ok_text="Видалити всі"):
            self._store.clear()
            self._changed()

    def _changed(self):
        self.render()
        self._on_change()

    def restyle(self):
        accent = get_accent()
        hover = accent_pair("Custom", accent)[1]
        restyle(self, accent, hover)
        self.close_btn.configure(fg_color=accent, hover_color=hover)
        self.banner.redraw()

    def _place(self, parent):
        try:
            w, h = start_size(self, self._mem, "profiles", (560, 520))
            x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
            y = parent.winfo_rooty() + 60
            self.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
            self.lift()
            self.focus_force()
            track(self, self._mem, "profiles")
        except Exception:
            pass
