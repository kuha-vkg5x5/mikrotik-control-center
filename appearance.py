"""Вікно «Вигляд»: тема День/Ніч/Система, готові кольори акценту й власний колір."""
from tkinter import colorchooser

import customtkinter as ctk

from banner import GradientBanner
from ui_apply import make_solid, restyle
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

    def __init__(self, parent, theme, accent, custom_hex, on_theme, on_accent, backgrounds=None, on_background=None,
                 glass=None, on_glass=None):
        super().__init__(parent)
        self.title("Вигляд")
        self.resizable(False, False)
        self.configure(fg_color=_pair("bg"))
        self.transient(parent)
        self._on_theme, self._on_accent = on_theme, on_accent
        self._on_background = on_background
        self._on_glass = on_glass
        self._glass = dict(glass or {"buttons": 60, "tabs": 60})
        self._backgrounds = dict(backgrounds or {})          # {'dark': '#...' або '', 'light': ...}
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

        if on_background:
            self._build_background_section(card)
        if on_glass:
            self._build_glass_section(card)

        self.done_btn = ctk.CTkButton(card, text="Готово", width=120, height=34, corner_radius=17, command=self.destroy)
        make_solid(self.done_btn)
        self.done_btn.pack(pady=(8, 18))
        self._mark_selected()
        self.restyle()
        self.bind("<Escape>", lambda e: self.destroy())
        self.after(10, self._place, parent)

    def _build_glass_section(self, card):
        """Повзунки прозорості: 0 % — суцільні плитки, 90 % — майже прозорі."""
        ctk.CTkLabel(card, text="Прозорість скла", font=ui_font(13, "bold")).pack(anchor="w", padx=22, pady=(12, 0))
        self.glass_sliders, self.glass_labels = {}, {}
        for kind, title in (("buttons", "Кнопки"), ("tabs", "Вкладки й картки")):
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=22, pady=(4, 0))
            ctk.CTkLabel(row, text=title, width=120, anchor="w", font=ui_font(12)).pack(side="left")
            slider = ctk.CTkSlider(row, from_=0, to=90, number_of_steps=18, width=170,
                                   command=lambda v, k=kind: self._glass_changed(k, v))
            slider.set(self._glass.get(kind, 60))
            slider.pack(side="left", padx=8)
            label = ctk.CTkLabel(row, text=f"{self._glass.get(kind, 60)} %", width=44, anchor="e", font=ui_font(12))
            label.pack(side="left")
            self.glass_sliders[kind], self.glass_labels[kind] = slider, label

    def _glass_changed(self, kind, value):
        value = int(round(float(value) / 5) * 5)
        if value == self._glass.get(kind):
            return
        self._glass[kind] = value
        self.glass_labels[kind].configure(text=f"{value} %")
        self._on_glass(kind, value)
        self.restyle()

    def _mode(self):
        """'light' або 'dark' — яка тема зараз видима (для «Система» береться системна)."""
        return "light" if str(ctk.get_appearance_mode()).lower() == "light" else "dark"

    def _build_background_section(self, card):
        self.bg_title = ctk.CTkLabel(card, text="", font=ui_font(13, "bold"))
        self.bg_title.pack(anchor="w", padx=22, pady=(10, 0))
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=22, pady=(6, 2))
        self.bg_in = ctk.CTkEntry(row, width=100, placeholder_text="#RRGGBB")
        self.bg_in.pack(side="left")
        self.bg_in.bind("<Return>", lambda e: self._apply_bg_hex())
        self.bg_pick_btn = ctk.CTkButton(row, text="Палітра…", width=90, command=self._pick_bg)
        self.bg_pick_btn.pack(side="left", padx=8)
        self.bg_reset_btn = ctk.CTkButton(row, text="Скинути", width=80, command=self._reset_bg)
        self.bg_reset_btn.pack(side="left")
        self.bg_hint = ctk.CTkLabel(card, text="Фон змінюється окремо від кольору акценту: картки й рамки підбираються автоматично.",
                                    font=ui_font(11), wraplength=380, justify="left", anchor="w", text_color=_pair("muted"))
        self.bg_hint.pack(anchor="w", padx=22, pady=(2, 0))
        self._refresh_bg_section()

    def _refresh_bg_section(self):
        mode = self._mode()
        self.bg_title.configure(text=f"Колір фону (тема «{'День' if mode == 'light' else 'Ніч'}»)")
        value = self._backgrounds.get(mode) or (LIGHT if mode == "light" else DARK)["bg"]
        self.bg_in.delete(0, "end")
        self.bg_in.insert(0, value)

    def _set_bg(self, value):
        mode = self._mode()
        self._backgrounds[mode] = value or ""
        self._on_background(mode, value or None)
        self._refresh_bg_section()
        self.restyle()

    def _apply_bg_hex(self):
        value = normalize_hex(self.bg_in.get())
        if not value:
            self.err.configure(text="Введіть колір у форматі #RRGGBB, наприклад #FFF1E6")
            return
        self.err.configure(text="")
        self._set_bg(value)

    def _pick_bg(self):
        _rgb, chosen = colorchooser.askcolor(color=self.bg_in.get(), parent=self, title="Колір фону")
        if chosen:
            self.bg_in.delete(0, "end")
            self.bg_in.insert(0, chosen)
            self._apply_bg_hex()

    def _reset_bg(self):
        self.err.configure(text="")
        self._set_bg(None)

    def restyle(self):
        """Підлаштовує кольори самого вікна під поточний акцент."""
        accent = get_accent()
        hover = accent_pair("Custom", accent)[1]
        restyle(self, accent, hover)
        buttons = [self.pick_btn, self.done_btn]
        if self._on_background:
            buttons += [self.bg_pick_btn, self.bg_reset_btn]
        for btn in buttons:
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
        if self._on_background:
            self._refresh_bg_section()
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
