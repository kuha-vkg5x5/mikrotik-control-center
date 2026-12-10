"""Допоміжні функції для файлів, що лежать поруч із програмою (іконка тощо)."""
import os
import sys


def resource_path(name):
    """Шлях до файлу, і в звичайному запуску, і всередині зібраного .exe (PyInstaller)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def set_window_icon(window, name="app.ico"):
    """Ставить іконку вікна. Затримка потрібна, бо customtkinter сам ставить свою через ~200 мс."""
    path = resource_path(name)
    if not os.path.exists(path):
        return False

    def apply():
        try:
            window.iconbitmap(path)
        except Exception:
            pass  # відсутня іконка не повинна ламати програму

    window.after(250, apply)
    return True
