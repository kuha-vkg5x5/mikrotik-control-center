"""Вікно «Вигляд»: тема День/Ніч/Система, готові кольори акценту й власний колір."""
from tkinter import colorchooser

import customtkinter as ctk

from banner import GradientBanner
from ui_apply import restyle
from ui_theme import ACCENT_PRESETS, CUSTOM_ACCENT, DARK, DEFAULT_CUSTOM, LIGHT, accent_pair, get_accent, is_valid_hex
from fonts import ui_font

# значення в settings.json -> підпис у вікні
THEME_LABELS = {"Light": "День", "Dark": "Ніч", "System": "Система"}
LABEL_TO_THEME = {v: k for k, v in THEME_LABELS.items()}


def normalize_hex(text):
    """'#abc123' / ' ABC123 ' -> '#ABC123'; некоректне -> None."""
    text = str(text or "").strip()
    if text and not text.startswith("#"):
        text = "#" + text
    return text.upper() if is_valid_hex(text) else None


def _pair(key):
    return (LIGHT[key], DARK[key])


class AppearanceDialog(ctk.CTkToplevel):
    """Живе налаштування: кожна зміна одразу застосовується через on_theme(тема) і on_accent(назва, hex)."""

    def __init__(self, parent, theme, accent, custom_hex, on_theme, on_accent):
        super().__init__(parent)
        self.title("Вигляд")
        self.resizable(False, False)
        self.configure(fg_color=_pair("bg"))
        self.transient(parent)
        self._on_theme, self._on_accent = on_theme, on_accent
        self.accent = accent
        self.custom_hex = custom_hex if is_valid_hex(custom_hex) else DEFAULT_CUSTOM

        card = ctk.CTkFrame(self, corner_radius=24, fg_color=_pair("surface"))
        card.pack(fill="both", expand=True, padx=12, pady=12)
        self.banner = GradientBanner(card, "Вигляд програми", "✦", subtitle="Застосовується одразу")
        self.banner.pack(fill="x", padx=12, pady=(12, 14))

        ctk.CTkLabel(card, text="Тема", font=ui_font(13, "bold")).pack(anchor="w", padx=22)
        self.theme_btn = ctk.CTkSegmentedButton(card, values=list(THEME_LABELS.values()), command=self._theme_changed)
        self.theme_btn.set(THEME_LABELS.get(theme, "Ніч"))
        self.theme_btn.pack(fill="x", padx=22, pady=(6, 14))

        ctk.CTkLabel(card, text="Колір акценту", font=ui_font(13, "bold")).pack(anchor="w", padx=22)
        self.swatches = {}
        grid = ctk.CTkFrame(card, fg_color="transparent")
        grid.pack(anchor="w", padx=18, pady=(6, 4))
        for i, name in enumerate(ACCENT_PRESETS):
            self.swatches[name] = self._swatch(grid, name, accent_pair(name)[0], i)
        self.swatches[CUSTOM_ACCENT] = self._swatch(grid, CUSTOM_ACCENT, self.custom_hex, len(ACCENT_PRESETS))

        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=22, pady=(8, 4))
        ctk.CTkLabel(row, text="Свій колір:", font=ui_font(12), text_color=_pair("muted")).pack(side="left")
        self.hex_in = ctk.CTkEntry(row, width=100, placeholder_text="#RRGGBB")
        self.hex_in.insert(0, self.custom_hex)
        self.hex_in.pack(side="left", padx=8)
        self.hex_in.bind("<Return>", lambda e: self._apply_hex())
        self.pick_btn = ctk.CTkButton(row, text="Палітра…", width=90, command=self._pick)
        self.pick_btn.pack(side="left")
        self.err = ctk.CTkLabel(card, text="", text_color="#FF5555", font=ui_font(11))
        self.err.pack(anchor="w", padx=22)

        self.done_btn = ctk.CTkButton(card, text="Готово", width=120, height=34, corner_radius=17, command=self.destroy)
        self.done_btn.pack(pady=(8, 18))
        self._mark_selected()
        self.restyle()
        self.bind("<Escape>", lambda e: self.destroy())
        self.after(10, self._place, parent)

    def restyle(self):
        """Підлаштовує кольори самого вікна під поточний акцент."""
        accent = get_accent()
        hover = accent_pair("Custom", accent)[1]
        restyle(self, accent, hover)
        for btn in (self.pick_btn, self.done_btn):
            btn.configure(fg_color=accent, hover_color=hover)
        self.banner.redraw()

    def _swatch(self, grid, name, color, col):
        btn = ctk.CTkButton(grid, text="", width=36, height=36, corner_radius=18, fg_color=color, hover_color=color,
                            border_width=0, command=lambda n=name: self._choose(n))
        btn.grid(row=0, column=col, padx=4, pady=2)
        return btn

    def _place(self, parent):
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        try:
            x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
            y = parent.winfo_rooty() + (parent.winfo_height() - h) // 3
            self.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
            self.lift()
        except Exception:
            pass

    def _mark_selected(self):
        for name, btn in self.swatches.items():
            on = name == self.accent
            btn.configure(text="✓" if on else "", border_width=3 if on else 0,
                          border_color=_pair("text"), text_color="#FFFFFF", font=ui_font(15, "bold"))

    def _bring_front(self):
        """Після зміни теми Windows може сховати вікно за головне; повертаємо його на передній план."""
        try:
            if not self.winfo_exists():
                return
            self.deiconify()
            self.lift()
            self.attributes("-topmost", True)
            self.after(300, self._drop_topmost)
            self.focus_force()
        except Exception:
            pass

    def _drop_topmost(self):
        try:
            self.attributes("-topmost", False)
        except Exception:
            pass

    def _theme_changed(self, label):
        self._on_theme(LABEL_TO_THEME[label])
        self.restyle()
        for delay in (50, 250, 700):         # CTk перемальовує заголовок вікна із затримкою
            self.after(delay, self._bring_front)

    def _choose(self, name):
        self.accent = name
        self.err.configure(text="")
        self._mark_selected()
        self._on_accent(name, self.custom_hex)
        self.restyle()

    def _apply_hex(self):
        value = normalize_hex(self.hex_in.get())
        if not value:
            self.err.configure(text="Введіть колір у форматі #RRGGBB, наприклад #E8478B")
            return
        self.custom_hex = value
        self.swatches[CUSTOM_ACCENT].configure(fg_color=value, hover_color=value)
        self.hex_in.delete(0, "end")
        self.hex_in.insert(0, value)
        self._choose(CUSTOM_ACCENT)

    def _pick(self):
        _rgb, chosen = colorchooser.askcolor(color=self.custom_hex, parent=self, title="Свій колір акценту")
        if chosen:
            self.hex_in.delete(0, "end")
            self.hex_in.insert(0, chosen)
            self._apply_hex()
