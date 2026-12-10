import os
import json
import hashlib
import customtkinter as ctk
from resources import set_window_icon
from ui_style import round_widgets
from ui_theme import DARK, LIGHT, VIOLET, VIOLET_HOVER, BAD
from fonts import apply_default_font, ui_font

from app_paths import data_path

LOCK_FILE = data_path("app_lock.json")

def _hash_password(password: str, salt: str) -> str:
    return hashlib.sha256((salt + password).encode("utf-8")).hexdigest()

class LoginWindow(ctk.CTk):
    def __init__(self):
        apply_default_font()
        super().__init__()
        set_window_icon(self)
        self.title("Авторизація — MikroTik Control Center")
        self.geometry("380x250")
        self.resizable(False, False)
        self.authenticated = False

        self.is_first_run = not os.path.exists(LOCK_FILE)
        title_text = "Створіть пароль для входу" if self.is_first_run else "Введіть пароль доступу"
        ctk.CTkLabel(self, text=title_text, font=ui_font(16, "bold")).pack(pady=(22, 12))

        self.pass1 = ctk.CTkEntry(self, placeholder_text="Пароль", show="*", width=240)
        self.pass1.pack(pady=6)
        self.pass1.focus()
        self.pass1.bind("<Return>", lambda e: self._submit())

        if self.is_first_run:
            self.pass2 = ctk.CTkEntry(self, placeholder_text="Повторіть пароль", show="*", width=240)
            self.pass2.pack(pady=6)
            self.pass2.bind("<Return>", lambda e: self._submit())

        self.err_lbl = ctk.CTkLabel(self, text="", text_color="#FF5555", font=ui_font(12))
        self.err_lbl.pack(pady=2)

        btn_text = "Зберегти та увійти" if self.is_first_run else "Увійти"
        ctk.CTkButton(self, text=btn_text, width=180, command=self._submit).pack(pady=10)
        self._style()
        round_widgets(self)

    def _style(self):
        pair = lambda k: (LIGHT[k], DARK[k])
        self.configure(fg_color=pair("bg"))
        for w in self.winfo_children():
            if isinstance(w, ctk.CTkButton):
                w.configure(fg_color=VIOLET, hover_color=VIOLET_HOVER)
        self.err_lbl.configure(text_color=BAD)

    def _submit(self):
        p1 = self.pass1.get()
        if not p1:
            self.err_lbl.configure(text="Введіть пароль!")
            return

        if self.is_first_run:
            p2 = self.pass2.get()
            if len(p1) < 4:
                self.err_lbl.configure(text="Мінімум 4 символи!")
                return
            if p1 != p2:
                self.err_lbl.configure(text="Паролі не співпадають!")
                return
            salt = os.urandom(16).hex()
            data = {"salt": salt, "hash": _hash_password(p1, salt)}
            with open(LOCK_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f)
            self.authenticated = True
            self.destroy()
        else:
            with open(LOCK_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if _hash_password(p1, data["salt"]) == data["hash"]:
                self.authenticated = True
                self.destroy()
            else:
                self.err_lbl.configure(text="Невірний пароль!")
                self.pass1.delete(0, "end")

def check_login() -> bool:
    login_app = LoginWindow()
    login_app.mainloop()
    return login_app.authenticated
