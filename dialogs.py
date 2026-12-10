"""Власні спливаючі вікна в сучасному стилі замість стандартних вікон Windows (messagebox)."""
import customtkinter as ctk

from resources import resource_path
from ui_theme import BAD, DARK, LIGHT, ORANGE, accent_pair, get_accent

# Вид вікна -> (символ у кружечку, колір)
KINDS = {
    "info": ("i", "accent"),
    "warning": ("!", ORANGE),
    "error": ("×", BAD),
}


def dialog_style(kind):
    """Символ і колір для виду вікна; невідомий вид трактуємо як info."""
    symbol, color = KINDS.get(kind, KINDS["info"])
    return symbol, (get_accent() if color == "accent" else color)


def _pair(key):
    return (LIGHT[key], DARK[key])


class ModernDialog(ctk.CTkToplevel):
    def __init__(self, parent, title, message, kind="info", button_text="OK", cancel_text=None):
        super().__init__(parent)
        self.result = False
        symbol, color = dialog_style(kind)
        self.title(title)
        self.resizable(False, False)
        self.configure(fg_color=_pair("bg"))
        self.transient(parent)

        card = ctk.CTkFrame(self, corner_radius=24, fg_color=_pair("surface"))
        card.pack(fill="both", expand=True, padx=12, pady=12)

        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=20, pady=(18, 6))
        badge = ctk.CTkLabel(head, text=symbol, width=40, height=40, corner_radius=20,
                             fg_color=color, text_color="#FFFFFF", font=("Segoe UI", 20, "bold"))
        badge.pack(side="left")
        ctk.CTkLabel(head, text=title, font=("Segoe UI", 17, "bold"), text_color=_pair("text"),
                     anchor="w").pack(side="left", padx=(12, 0))

        ctk.CTkLabel(card, text=message, justify="left", anchor="w", wraplength=400,
                     font=("Segoe UI", 13), text_color=_pair("muted")).pack(fill="x", padx=22, pady=(6, 14))

        buttons = ctk.CTkFrame(card, fg_color="transparent")
        buttons.pack(pady=(0, 18))
        if cancel_text:
            ctk.CTkButton(buttons, text=cancel_text, width=120, height=34, corner_radius=17,
                          fg_color=_pair("surface2"), hover_color=_pair("border"), text_color=_pair("text"),
                          command=self.close).pack(side="left", padx=6)
        self.ok_btn = ctk.CTkButton(buttons, text=button_text, width=120, height=34, corner_radius=17,
                                    fg_color=get_accent(), hover_color=accent_pair("Custom", get_accent())[1], command=self._accept)
        self.ok_btn.pack(side="left", padx=6)

        self.bind("<Return>", lambda e: self._accept())
        self.bind("<Escape>", lambda e: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(10, self._place_and_grab, parent)

    def _place_and_grab(self, parent):
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        try:
            x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
            y = parent.winfo_rooty() + (parent.winfo_height() - h) // 3
        except Exception:
            x, y = 200, 200
        self.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
        try:
            self.lift()
            self.grab_set()
            self.ok_btn.focus_set()
        except Exception:
            pass  # якщо вікно ще не готове, просто працюємо без блокування батьківського

    def _accept(self):
        self.result = True
        self.close()

    def close(self):
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()


def _show(parent, title, message, kind, wait=True):
    dlg = ModernDialog(parent, title, message, kind)
    if wait:
        parent.wait_window(dlg)
    return dlg


def show_info(parent, title, message, wait=True):
    return _show(parent, title, message, "info", wait)


def show_warning(parent, title, message, wait=True):
    return _show(parent, title, message, "warning", wait)


def show_error(parent, title, message, wait=True):
    return _show(parent, title, message, "error", wait)


def confirm(parent, title, message, ok_text="Так", cancel_text="Скасувати", kind="warning"):
    """Запитує підтвердження; повертає True лише якщо натиснуто головну кнопку."""
    dlg = ModernDialog(parent, title, message, kind, button_text=ok_text, cancel_text=cancel_text)
    parent.wait_window(dlg)
    return dlg.result
