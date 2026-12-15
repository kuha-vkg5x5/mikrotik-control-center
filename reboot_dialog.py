"""Невелике вікно «логін і пароль» для перезавантаження іншого роутера."""
import customtkinter as ctk

from dialogs import _pair
from fonts import ui_font
from ui_theme import get_accent


class LoginPrompt(ctk.CTkToplevel):
    """Запитує логін і пароль. Після закриття: self.result = (логін, пароль) або None."""

    def __init__(self, parent, host, username="admin", password=""):
        super().__init__(parent)
        self.result = None
        self.title("Перезавантаження роутера")
        self.resizable(False, False)
        self.configure(fg_color=_pair("bg"))
        self.transient(parent)
        card = ctk.CTkFrame(self, corner_radius=20, fg_color=_pair("surface"))
        card.pack(fill="both", expand=True, padx=12, pady=12)
        ctk.CTkLabel(card, text=f"Вхід на {host}", font=ui_font(15, "bold"), text_color=_pair("text")).pack(padx=24, pady=(18, 4))
        ctk.CTkLabel(card, text="Введіть логін і пароль цього MikroTik.", font=ui_font(12),
                     text_color=_pair("text")).pack(padx=24, pady=(0, 10))
        self.user_in = ctk.CTkEntry(card, width=260, placeholder_text="Логін")
        self.user_in.pack(padx=24, pady=4)
        self.user_in.insert(0, username)
        self.pass_in = ctk.CTkEntry(card, width=260, show="*", placeholder_text="Пароль")
        self.pass_in.pack(padx=24, pady=4)
        if password:
            self.pass_in.insert(0, password)
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(pady=(12, 18))
        ctk.CTkButton(row, text="Скасувати", width=110, height=32, corner_radius=16, fg_color=_pair("surface2"),
                      hover_color=_pair("border"), text_color=_pair("text"), command=self.close).pack(side="left", padx=6)
        self.ok_btn = ctk.CTkButton(row, text="Перезавантажити", width=140, height=32, corner_radius=16,
                                    fg_color=get_accent(), command=self._accept)
        self.ok_btn.pack(side="left", padx=6)
        self.bind("<Return>", lambda e: self._accept())
        self.bind("<Escape>", lambda e: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(10, self._grab)

    def _grab(self):
        try:
            self.lift()
            self.grab_set()
            (self.pass_in if self.user_in.get() else self.user_in).focus_set()
        except Exception:
            pass

    def _accept(self):
        user, password = self.user_in.get().strip(), self.pass_in.get()
        if user and password:
            self.result = (user, password)
            self.close()

    def close(self):
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()


def ask_login(parent, host, username="admin", password=""):
    dlg = LoginPrompt(parent, host, username, password)
    parent.wait_window(dlg)
    return dlg.result
