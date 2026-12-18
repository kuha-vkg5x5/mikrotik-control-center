import os, sys, time, threading
from collections import deque
import customtkinter as ctk
from tkinter import filedialog
from dialogs import confirm, show_error, show_info, show_warning
from core_mikrotik import MikroTikManager, build_backup_name
from settings import load_settings, save_settings
from resources import set_window_icon
from ui_style import round_widgets
from ui_theme import BAD, CYAN, DARK, GOOD, LIGHT, ORANGE, VIOLET, accent_pair, apply_background, get_accent, get_glass, palette, set_accent, set_glass
from flow_layout import FlowLayout, make_flow
from table_text import format_table
from mem_format import detail_lines
from nav_tabs import NavTabs
from appearance import AppearanceDialog
from ui_apply import install_button_contrast, make_solid, recolor, restyle
from stat_cards import StatRow
from chart_panel import ChartPanel
from fw_analytics import (build_sample, count_new_offenders, deltas, group_by, history_to_csv, offender_keys,
                          parse_names, sum_window, summarize_address_lists, summarize_rules, window_deltas)
from fw_history import (add_sample, baseline_path, clear_history, history_path, load_baseline, load_history,
                        save_baseline, save_history, should_store)
from tunnels import PROTOCOLS, count_states, diff_tunnels, filter_rows, row_tag, row_text, HEADER as TUNNEL_HEADER
from topology_view import TopologyView
from client_actions import device_title, saved_login
from core_mikrotik import reboot_router
from reboot_dialog import ask_login
import subprocess
import fw_blocking
from connect_options import (API_PORT, API_SSL_PORT, connection_hint, find_winbox, parse_port, port_problem, winbox_command)
from devices_view import DOT, ONLINE_COLOR, OFFLINE_COLOR, build_header, build_rows, build_summary
from router_info import format_router_summary, format_router_details
from fonts import apply_default_font, mono_font, ui_font
from app_paths import migrate_legacy
import internet_status as inet
from internet_view import InternetDialog, InternetPanel
from ping_dialog import PingDialog
from credentials import CredentialStore
from profiles_dialog import ProfilesDialog, profile_label
from app_paths import data_path
import tkinter as tk
import layout_prefs as lp
import traffic_usage as tu
from traffic_chart import TrafficChart
from layout_dialog import LayoutDialog
from ping_tool import device_target, device_targets, tunnel_targets, tunnel_targets_all

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")
apply_default_font()


def _pair(key):
    """(світла, темна) пара кольорів для customtkinter: тема перемикається сама."""
    return (LIGHT[key], DARK[key])

NO_ROUTER_TEXT = "Роутер: не підключено"
PROFILE_PLACEHOLDER = "Збережені пристрої"
PROFILE_MANAGE = "⚙ Керувати збереженими…"


FW_PERIODS = {"1 год": 3600, "24 год": 86400, "7 днів": 604800}


install_button_contrast()          # текст кнопок сам стає темним на світлій заливці й світлим на темній


class FullMikroTikApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        set_window_icon(self)
        self.title("MikroTik Control Center v4 (Live Graphs)")
        self.settings = load_settings()
        if self.settings.get("ui_style") != 3:                 # перехід на зелений стиль: один раз ставимо зелений акцент і стандартний фон
            self.settings["accent"], self.settings["ui_style"] = "Green", 3
            self.settings["bg_dark"] = self.settings["bg_light"] = ""
            save_settings(self.settings)
        apply_background("dark", self.settings.get("bg_dark") or None)       # власні кольори фону — до створення віджетів
        apply_background("light", self.settings.get("bg_light") or None)
        set_glass("buttons", self.settings.get("glass_buttons", 60))                 # прозорість скляних кнопок і плиток
        set_glass("tabs", self.settings.get("glass_tabs", 60))
        self._restore_window()
        self.size_memory = lp.SizeMemory(self.settings["dialog_sizes"], self._save_settings)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        ctk.set_appearance_mode(self.settings["theme"].lower())
        self.mt = MikroTikManager()
        self.creds = CredentialStore(data_path("devices.json"))
        self.is_connected = False
        self.monitoring_active = False
        self.fw_mon_active = False
        self.topo_live_active = False
        self.tun_live_active = False
        self.tunnel_rows = []
        self.fw_samples = []
        self.fw_router = None
        self.fw_history_file = None
        self.fw_now = None
        self.fw_ips_base = None                             # порушники на момент «Скинути лічильники»
        self._fw_ips_reset_pending = False
        self._tunnel_prev = None
        self.inet_state = {"last_ok": None, "events": []}   # історія перепадів інтернету
        self.inet_samples = deque(maxlen=720)               # (час, якість 0/1/2) для графіка наявності інтернету, ~2 год
        self.inet_router = None
        self.usage = {"ifaces": {}}        # споживання трафіку: історія й лічильники по інтерфейсах
        self.usage_file = self.usage_router = None
        self._usage_saved, self._usage_gen, self._mon_view = 0.0, 0, "live"
        self._tab_gen = 0            # збільшується при кожному переході між вкладками (будить цикли опитування)
        self.inet_details = []
        self._dev_rows, self.dev_sel_ip, self.tun_sel_key = [], None, None
        self._dev_by_ip = {}         # ip -> запис пристрою (mac, інтерфейс) для дій над вибраним клієнтом
        self.inet_file = None
        self._inet_saved = 0.0
        self._dev_gen = 0
        self._inet_fast = False                             # після збою перевіряємо частіше
        self._inet_kick = False
        self._inet_gen = 0                                  # номер поточного циклу перевірки (старі цикли самі зупиняються)
        self.accent_color = accent_pair("Orange")[0]
        # історія вимірювань: (час, cpu, rx, tx); 180 точок ≈ 6 хв при кроці 2 с
        self.samples = deque(maxlen=180)
        self._flow_frames = []
        self._build_top_bar()
        self._build_info_bar()
        self._build_log_area()      # першою, щоб панель логів завжди мала своє місце внизу, а вкладки займали решту
        self._build_tabs()
        for frame in self._flow_frames:
            make_flow(frame)             # панелі кнопок переносяться на новий рядок у вузькому вікні
        self.styled_buttons += [self.info_btn, self.look_btn, self.inet_panel.open_btn, self.inet_panel.refresh_btn, self.win_btn, self.dev_ping_btn,
                                self.dev_ping_all_btn, self.dev_reconnect_btn, self.dev_wol_btn, self.dev_reboot_btn, self.winbox_btn, self.auth_btn, self.tun_ping_btn, self.tun_ping_all_btn]
        self._apply_modern_theme()
        round_widgets(self)
        self.change_accent(self.settings["accent"])
        self._apply_fonts()
        self._refresh_profiles()
        self._autofill_last()
        self._login_mode = False
        self._main_geo = None
        self.bind("<Escape>", lambda e: self._close_login_card() if self._login_mode else None)
        self.after(500, lambda: self._set_login_mode(True))     # картка входу з'являється поверх розмитого основного вікна

    def _build_top_bar(self):
        top = self.top_frame = ctk.CTkFrame(self, corner_radius=10)
        top.pack(fill="x", padx=15, pady=8)
        self.host_in = ctk.CTkEntry(top, placeholder_text="IP роутера", width=130)
        self.host_in.insert(0, self.settings["host"])
        self.host_in.pack(side="left", padx=5, pady=8)
        self.user_in = ctk.CTkEntry(top, placeholder_text="Логін", width=90)
        self.user_in.insert(0, self.settings["username"])
        self.user_in.pack(side="left", padx=5)
        self.pass_in = ctk.CTkEntry(top, placeholder_text="Пароль", show="*", width=110)
        self.pass_in.pack(side="left", padx=5)
        self.port_in = ctk.CTkEntry(top, placeholder_text="Порт", width=58)
        self.port_in.insert(0, str(self.settings["api_port"]))
        self.port_in.pack(side="left", padx=(5, 2))
        self.ssl_chk = ctk.CTkCheckBox(top, text="SSL", width=50, checkbox_width=20, checkbox_height=20, command=self._ssl_toggled)
        self.ssl_chk.pack(side="left", padx=(2, 4))
        if self.settings["use_ssl"]:
            self.ssl_chk.select()
        self.conn_btn = ctk.CTkButton(top, text="Підключитись", width=115, command=self.toggle_conn)
        make_solid(self.conn_btn)                           # головна кнопка лишається яскравою, як на прикладі
        self.conn_btn.pack(side="left", padx=8)
        self.remember_chk = ctk.CTkCheckBox(top, text="Запам'ятати", width=100, checkbox_width=20, checkbox_height=20)
        self.remember_chk.pack(side="left", padx=(2, 6))
        self.profile_menu = ctk.CTkOptionMenu(top, values=[PROFILE_PLACEHOLDER], width=200, command=self._profile_chosen)
        self.profile_menu.pack(side="left", padx=4)
        self.look_btn = ctk.CTkButton(top, text="Вигляд", width=100, command=self.open_appearance)
        self.look_btn.pack(side="right", padx=8)
        self.win_btn = ctk.CTkButton(top, text="Вікна", width=80, command=self.open_layout)
        self.win_btn.pack(side="right", padx=4)
        self.winbox_btn = ctk.CTkButton(top, text="WinBox", width=90, command=self.open_winbox)
        self.winbox_btn.pack(side="right", padx=4)
        self.auth_btn = ctk.CTkButton(top, text="Авторизація", width=110, command=self._open_login_card)
        self.card_close = ctk.CTkButton(top, text="✕", width=34, fg_color=("#9AA8A0", "#2A3B33"), hover_color=("#7F8F86", "#3A5246"),
                                        command=self._close_login_card)
        self.conn_lbl = ctk.CTkLabel(top, text="", font=ui_font(13, "bold"))
        self._card_flow = FlowLayout(top, items=lambda: [])
        self._login_widgets = [(self.host_in, dict(side="left", padx=5, pady=8)), (self.user_in, dict(side="left", padx=5)),
                               (self.pass_in, dict(side="left", padx=5)), (self.port_in, dict(side="left", padx=(5, 2))),
                               (self.ssl_chk, dict(side="left", padx=(2, 4))), (self.conn_btn, dict(side="left", padx=8)),
                               (self.remember_chk, dict(side="left", padx=(2, 6))), (self.profile_menu, dict(side="left", padx=4))]

    def _card_items(self):
        left = [(w, True, o.get("padx", 0), o.get("pady", 0)) for w, o in self._login_widgets]
        right = [(self.winbox_btn, False, 4, 0), (self.win_btn, False, 4, 0), (self.look_btn, False, 8, 0), (self.card_close, False, (0, 6), 0)]
        return left + right[::-1][::-1]

    def _open_login_card(self):
        """Повторна авторизація: знову показує картку входу поверх розмитого вікна."""
        self._set_login_mode(True)

    def _close_login_card(self):
        """Закриває картку входу без підключення — можна просто дивитися інтерфейс."""
        self._set_login_mode(False, connected=self.is_connected)

    def _pack_compact(self, connected):
        """Звичайна верхня панель: статус і кнопки (без полів входу)."""
        for widget in self.top_frame.winfo_children():
            widget.pack_forget()
            widget.place_forget()
        self.look_btn.pack(side="right", padx=8)
        self.win_btn.pack(side="right", padx=4)
        self.winbox_btn.pack(side="right", padx=4)
        self.auth_btn.pack(side="right", padx=4)
        if connected:
            self.conn_lbl.configure(text="● " + self.host_in.get().strip())
            self.conn_lbl.pack(side="left", padx=(14, 4), pady=8)
            self.conn_btn.pack(side="left", padx=8)
        else:
            self.conn_lbl.configure(text="○ Не підключено")
            self.conn_lbl.pack(side="left", padx=(14, 4), pady=8)

    def _fit_card(self, event=None):
        """Ширина картки: у широкому вікні — в один рядок, у вузькому — переноситься на кілька рядків."""
        if not self._login_mode:
            return
        total = sum(w.winfo_reqwidth() + 12 for w, *_ in self._card_flow_items()) + 30
        ww = max(1, self.winfo_width())
        self.top_frame.place_configure(relwidth=min(0.96, total / ww))

    def _card_flow_items(self):
        return self._card_items()

    def _set_login_mode(self, on, connected=False):
        """Вікно входу: поверх основного вікна — картка підключення, а все за нею розмите й затемнене."""
        if on == self._login_mode:
            return
        self._login_mode = on
        top = self.top_frame
        if on:
            top.pack_forget()
            self.update_idletasks()
            self._login_overlay = overlay = tk.Canvas(self, highlightthickness=0, bd=0, cursor="arrow")
            overlay.place(x=0, y=0, relwidth=1, relheight=1)
            self._blur_source = self._grab_blurred()
            overlay.bind("<Configure>", lambda e: (self._paint_overlay(), self._fit_card()))
            self._paint_overlay()
            for widget in top.pack_slaves():
                widget.pack_forget()
            self.conn_lbl.pack_forget()
            top.configure(corner_radius=18, border_width=2, border_color=get_accent())
            self._card_flow.set_items(self._card_items())
            self._card_flow.enable()
            top.place(relx=0.5, rely=0.42, anchor="center")
            self._fit_card()
            top.lift()
        else:
            overlay = getattr(self, "_login_overlay", None)
            top.place_forget()
            self._card_flow.disable()
            if overlay is not None:
                overlay.destroy()
                self._login_overlay = None
            top.configure(corner_radius=10, border_width=0)
            self._pack_compact(connected)
            top.pack(fill="x", padx=15, pady=8, before=self.info_bar)
            self.after(60, self._sync_block_panel)

    def _grab_blurred(self):
        """Знімок головного вікна, розмитий і затемнений (на випадок збою — просто темна заливка)."""
        try:
            from PIL import ImageFilter, ImageGrab
            x, y, w, h = self.winfo_rootx(), self.winfo_rooty(), self.winfo_width(), self.winfo_height()
            shot = ImageGrab.grab(bbox=(x, y, x + w, y + h)).convert("RGB")
            small = shot.resize((max(1, w // 3), max(1, h // 3)))
            return small.filter(ImageFilter.GaussianBlur(5))
        except Exception:
            return None

    def _paint_overlay(self):
        overlay = getattr(self, "_login_overlay", None)
        if overlay is None:
            return
        w, h = max(1, overlay.winfo_width()), max(1, overlay.winfo_height())
        pal = palette(ctk.get_appearance_mode())
        overlay.delete("all")
        overlay.configure(bg=pal["bg"])
        src = getattr(self, "_blur_source", None)
        if src is not None:
            from PIL import Image, ImageTk
            shade = Image.new("RGB", src.size, pal["bg"])
            img = Image.blend(src, shade, 0.45).resize((w, h), Image.BILINEAR)
            self._overlay_photo = ImageTk.PhotoImage(img)
            overlay.create_image(0, 0, image=self._overlay_photo, anchor="nw")

    def _tabs_reordered(self, names):
        self.settings["tab_order"] = names
        self._schedule_save()

    def _build_info_bar(self):
        bar = self.info_bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=15, pady=(0, 2))
        self.info_lbl = ctk.CTkLabel(bar, text=NO_ROUTER_TEXT, font=ui_font(12), anchor="w")
        self.info_lbl.pack(side="left", padx=5)
        self.info_btn = ctk.CTkButton(bar, text="Детальніше", width=100, height=24, command=self.show_router_details)
        self.info_btn.pack(side="right", padx=5)

    def _build_tabs(self):
        self.tabs = NavTabs(self)
        self.tabs.pack(fill="both", expand=True, padx=15, pady=4)
        self.tabs.on_change = self._on_tab_changed
        self.tabs.on_reorder = self._tabs_reordered
        self.tab_mon = self.tabs.add("Моніторинг", "Моніторинг", "monitor")
        self.tab_dev = self.tabs.add("Підключені пристрої", "Пристрої", "devices")
        self.tab_topo = self.tabs.add("Топологія", "Топологія", "topology")
        self.tab_vpn = self.tabs.add("VPN-тунелі", "VPN-тунелі", "vpn")
        self.tab_fw_mon = self.tabs.add("Моніторинг Firewall", "Firewall-монітор", "firewall")
        self.tab_bkp = self.tabs.add("Резервні копії", "Резервні копії", "backup")
        self.tabs.apply_order(self.settings.get("tab_order", []))          # порядок вкладок, збережений користувачем

        mon_top = ctk.CTkFrame(self.tab_mon, fg_color="transparent")

        self._flow_frames.append(mon_top)
        mon_top.pack(fill="x", pady=4)
        self.iface_menu = ctk.CTkOptionMenu(mon_top, values=["Спочатку підключіться"], width=190,
                                            command=self._iface_changed)
        self.iface_menu.pack(side="left", padx=5)
        self.mon_btn = ctk.CTkButton(mon_top, text="Запустити оновлення (2с)", width=180, command=self.toggle_monitoring)
        self.mon_btn.pack(side="left", padx=5)
        self.mon_view = ctk.CTkSegmentedButton(mon_top, values=["Швидкість і CPU", "Споживання трафіку"],
                                               command=self._show_mon_view)
        self.mon_view.set("Швидкість і CPU")
        self.mon_view.pack(side="right", padx=5)
        self.mon_live = ctk.CTkFrame(self.tab_mon, fg_color="transparent")
        self.mon_live.pack(fill="both", expand=True)
        self.inet_panel = InternetPanel(self.mon_live, self.open_internet, self.refresh_internet_now)
        self.inet_panel.pack(fill="x", padx=5, pady=(2, 2))
        self.mon_cards = StatRow(self.mon_live, [
            ("cpu", "CPU", ORANGE, "%", False),
            ("ram", "RAM (оперативна)", "#F5C518", "%", False),
            ("disk", "Внутрішня пам'ять", CYAN, "%", False),
        ])
        self.mon_cards.pack(fill="x", pady=(2, 4))

        self._build_usage_page()
        dev_ctrl = ctk.CTkFrame(self.tab_dev, fg_color="transparent")
        self._flow_frames.append(dev_ctrl)
        dev_ctrl.pack(fill="x", pady=5)
        self.dev_refresh_btn = ctk.CTkButton(dev_ctrl, text="Оновити список пристроїв", width=180, command=self.refresh_devices)
        self.dev_refresh_btn.pack(side="left", padx=5)
        self.dev_only_online = ctk.CTkCheckBox(dev_ctrl, text="Тільки ONLINE", command=self.refresh_devices)
        self.dev_only_online.pack(side="left", padx=10)
        self.dev_ping_btn = ctk.CTkButton(dev_ctrl, text="Пінг вибраного", width=130, command=self.ping_selected_device)
        self.dev_ping_btn.pack(side="left", padx=4)
        self.dev_ping_all_btn = ctk.CTkButton(dev_ctrl, text="Пінг усіх онлайн", width=140, command=self.ping_all_devices)
        self.dev_ping_all_btn.pack(side="left", padx=4)
        self.dev_reconnect_btn = ctk.CTkButton(dev_ctrl, text="Перепідключити", width=130, command=self.reconnect_selected_device)
        self.dev_reconnect_btn.pack(side="left", padx=4)
        self.dev_wol_btn = ctk.CTkButton(dev_ctrl, text="Розбудити (WoL)", width=130, command=self.wake_selected_device)
        self.dev_wol_btn.pack(side="left", padx=4)
        self.dev_reboot_btn = ctk.CTkButton(dev_ctrl, text="Перезавантажити роутер", width=170, command=self.reboot_selected_router)
        self.dev_reboot_btn.pack(side="left", padx=4)
        self.dev_block_btn = ctk.CTkButton(dev_ctrl, text="Заблокувати IP", width=120, fg_color="#D9534F", hover_color="#B52B27", command=self.block_selected_device)
        self.dev_block_btn.pack(side="right", padx=5)
        self.dev_block_ip = ctk.CTkEntry(dev_ctrl, placeholder_text="IP для блокування", width=150)
        self.dev_block_ip.pack(side="right", padx=5)
        self.dev_cards = StatRow(self.tab_dev, [
            ("total", "Всього пристроїв", "accent", "", True),
            ("online", "Онлайн", GOOD, "", True),
            ("offline", "Офлайн", BAD, "", False),
        ])
        self.dev_cards.pack(fill="x", pady=(2, 4))
        self.dev_table_box = ctk.CTkTextbox(self.tab_dev, height=230, font=("Consolas", 11))
        self.dev_table_box.pack(fill="both", expand=True, padx=5, pady=4)
        self.dev_table_box.tag_config("online", foreground=ONLINE_COLOR)
        self.dev_table_box.tag_config("offline", foreground=OFFLINE_COLOR)
        self.dev_table_box.bind("<ButtonRelease-1>", self._dev_click)
        self.dev_table_box.bind("<Double-Button-1>", lambda e: (self._dev_click(e), self.ping_selected_device()))

        topo_ctrl = ctk.CTkFrame(self.tab_topo, fg_color="transparent")

        self._flow_frames.append(topo_ctrl)
        topo_ctrl.pack(fill="x", pady=5)
        self.topo_refresh_btn = ctk.CTkButton(topo_ctrl, text="Оновити зараз", width=120, command=self.refresh_topology_once)
        self.topo_refresh_btn.pack(side="left", padx=5)
        self.topo_live_btn = ctk.CTkButton(topo_ctrl, text="Автооновлення (3с)", width=150, command=self.toggle_topology_live)
        self.topo_live_btn.pack(side="left", padx=5)
        self.topo_reset_btn = ctk.CTkButton(topo_ctrl, text="Розташувати заново", width=150, command=lambda: self.topology_view.reset_positions())
        self.topo_reset_btn.pack(side="left", padx=5)
        self.topology_view = TopologyView(self.tab_topo)
        self.topology_view.pack(fill="both", expand=True)

        tun_ctrl = ctk.CTkFrame(self.tab_vpn, fg_color="transparent")

        self._flow_frames.append(tun_ctrl)
        tun_ctrl.pack(fill="x", pady=5)
        self.tun_refresh_btn = ctk.CTkButton(tun_ctrl, text="Оновити зараз", width=120, command=self.refresh_tunnels_once)
        self.tun_refresh_btn.pack(side="left", padx=5)
        self.tun_live_btn = ctk.CTkButton(tun_ctrl, text="Автооновлення (5с)", width=150, command=self.toggle_tunnels_live)
        self.tun_live_btn.pack(side="left", padx=5)
        self.tun_ping_btn = ctk.CTkButton(tun_ctrl, text="Пінг вибраного", width=130, command=self.ping_selected_tunnel)
        self.tun_ping_btn.pack(side="left", padx=4)
        self.tun_ping_all_btn = ctk.CTkButton(tun_ctrl, text="Пінг усіх онлайн", width=140, command=self.ping_all_tunnels)
        self.tun_ping_all_btn.pack(side="left", padx=4)
        self.tun_filter = ctk.CTkSegmentedButton(tun_ctrl, values=["Всі", *PROTOCOLS], command=lambda v: self._render_tunnels())
        self.tun_filter.set("Всі")
        self.tun_filter.pack(side="right", padx=5)
        self.tun_cards = StatRow(self.tab_vpn, [
            ("total", "Всього тунелів / клієнтів", "accent", "", True),
            ("online", "Онлайн", GOOD, "", True),
            ("offline", "Офлайн / вимкнено", BAD, "", False),
        ])
        self.tun_cards.pack(fill="x", pady=(2, 4))
        self.tun_box = ctk.CTkTextbox(self.tab_vpn, height=230, font=("Consolas", 11), wrap="none")
        self.tun_box.pack(fill="both", expand=True, padx=5, pady=4)
        self.tun_box.tag_config("online", foreground=ONLINE_COLOR)
        self.tun_box.tag_config("offline", foreground=OFFLINE_COLOR)
        self.tun_box.tag_config("disabled", foreground="#8E8EA0")
        self.tun_box.bind("<ButtonRelease-1>", self._tun_click)
        self.tun_box.bind("<Double-Button-1>", lambda e: (self._tun_click(e), self.ping_selected_tunnel()))
        self._render_tunnels()

        fw_ctrl = ctk.CTkFrame(self.tab_fw_mon, fg_color="transparent")

        self._flow_frames.append(fw_ctrl)
        fw_ctrl.pack(fill="x", pady=5)
        self.fw_table_menu = ctk.CTkOptionMenu(fw_ctrl, values=["filter", "nat", "mangle", "raw"], width=110)
        self.fw_table_menu.pack(side="left", padx=5)
        self.fw_refresh_btn = ctk.CTkButton(fw_ctrl, text="Оновити зараз", width=120, command=self.refresh_fw_once)
        self.fw_refresh_btn.pack(side="left", padx=5)
        self.fw_live_btn = ctk.CTkButton(fw_ctrl, text="Автооновлення (2с)", width=150, command=self.toggle_fw_live)
        self.fw_live_btn.pack(side="left", padx=5)
        self.fw_reset_btn = ctk.CTkButton(fw_ctrl, text="Скинути все", width=120, fg_color="#7A7A7A", hover_color="#5A5A5A", command=self.run_fw_reset)
        self.fw_reset_btn.pack(side="right", padx=5)
        fw_ctrl2 = ctk.CTkFrame(self.tab_fw_mon, fg_color="transparent")
        self._flow_frames.append(fw_ctrl2)
        fw_ctrl2.pack(fill="x", pady=(0, 4))
        self.fw_view = ctk.CTkSegmentedButton(fw_ctrl2, values=["Аналітика", "Історія", "Правила"], command=self._show_fw_view)
        self.fw_view.pack(side="left", padx=5)
        self.fw_period = ctk.CTkSegmentedButton(fw_ctrl2, values=list(FW_PERIODS), command=lambda v: self._render_fw_analytics())
        self.fw_period.set("1 год")
        self.fw_period.pack(side="left", padx=5)
        self.fw_clear_btn = ctk.CTkButton(fw_ctrl2, text="Очистити історію", width=130, fg_color="#7A7A7A", hover_color="#5A5A5A", command=self.clear_fw_history)
        self.fw_clear_btn.pack(side="right", padx=5)
        self.fw_export_btn = ctk.CTkButton(fw_ctrl2, text="Експорт CSV", width=110, command=self.export_fw_history)
        self.fw_export_btn.pack(side="right", padx=5)
        self.wan_in = ctk.CTkEntry(fw_ctrl2, placeholder_text="WAN: імена інтерфейсів/списків", width=200)
        self.wan_in.insert(0, self.settings["wan_names"])
        self.wan_in.pack(side="right", padx=5)
        self.wan_in.bind("<Return>", lambda e: self._wan_names_changed())
        self.wan_in.bind("<FocusOut>", lambda e: self._wan_names_changed())

        self.fw_body = ctk.CTkFrame(self.tab_fw_mon, fg_color="transparent")
        self.fw_body.pack(fill="both", expand=True)
        self.fw_analytics_frame = ctk.CTkFrame(self.fw_body, fg_color="transparent")
        self.fw_history_frame = ctk.CTkFrame(self.fw_body, fg_color="transparent")
        self.fw_rules_frame = ctk.CTkFrame(self.fw_body, fg_color="transparent")

        self.fw_cards = StatRow(self.fw_analytics_frame, [
            ("wan", "Заблоковано з WAN", ORANGE, "", False),
            ("invalid", "Invalid-пакети", BAD, "", False),
            ("ips", "IP-порушники", "accent", "", False),
            ("input", "Вхідні (input)", "#F5C518", "", False),
            ("forward", "Прохідні (forward)", CYAN, "", False),
            ("output", "Вихідні (output)", GOOD, "", False),
        ])
        self.fw_cards.pack(fill="x", pady=(0, 4))
        fw_mid = ctk.CTkFrame(self.fw_analytics_frame, fg_color="transparent")
        fw_mid.pack(fill="both", expand=True)
        fw_right = ctk.CTkFrame(fw_mid, fg_color="transparent", width=470)
        fw_right.pack(side="right", fill="both", expand=True, padx=5, pady=2)   # графік прибрано: панель на всю ширину
        fw_right.pack_propagate(False)
        self.fw_right = fw_right        # порожнє місце: поверх нього лежить панель «Блокування» (до самого низу вікна)
        self.fw_block_panel = ctk.CTkFrame(self.tab_fw_mon, corner_radius=14, fg_color=_pair("surface2"))
        self.fw_block_panel.pack_propagate(False)             # розмір панелі задаємо ми, а не її вміст
        ctk.CTkLabel(self.fw_block_panel, text="Блокування", font=ui_font(13, "bold"), anchor="w").pack(side="top", fill="x", padx=12, pady=(8, 0))
        self.fw_blocking_box = ctk.CTkTextbox(self.fw_block_panel, font=ui_font(11), wrap="word", state="disabled")
        self.fw_blocking_box.pack(side="top", fill="both", expand=True, padx=6, pady=6)
        self._blocking_lines, self._blocking_shown = [], None
        self._sync_job = None
        self.bind("<Configure>", lambda e: (self._schedule_block_sync(), self._cap_log()) if e.widget is self else None, add="+")
        self.minsize(620, 440)
        self._blocking_at = 0.0
        self._show_blocking()
        self.fw_chart = ChartPanel(fw_mid, "Блокування", [
            {"key": "wan", "label": "WAN", "unit": "pkt", "color": ORANGE, "band": True},
            {"key": "rest", "label": "решта", "unit": "pkt", "color": "accent", "band": False}], height=1.6)
        # графік «Блокування» прибрано з екрана (об'єкт лишається, щоб решта коду працювала без змін)

        self.fw_history_box = ctk.CTkTextbox(self.fw_history_frame, font=("Consolas", 11), wrap="none")
        self.fw_history_box.pack(fill="both", expand=True, padx=5, pady=4)

        self.fw_summary_lbl = ctk.CTkLabel(self.fw_rules_frame, text="Активних з'єднань: -  |  У списку PY_BLOCKLIST: -", font=ui_font(13, "bold"))
        self.fw_summary_lbl.pack(anchor="w", padx=8, pady=(2, 4))
        self.fw_table_box = ctk.CTkTextbox(self.fw_rules_frame, height=290, font=("Consolas", 11))
        self.fw_table_box.pack(fill="both", expand=True, padx=5, pady=4)
        self.fw_view.set("Аналітика")
        self._show_fw_view("Аналітика")
        self._render_fw_analytics()

        ctk.CTkLabel(self.tab_bkp, text="Створює .backup та .rsc на роутері, завантажує в папку backups (у даних програми) і видаляє з роутера.").pack(pady=15)
        name_row = ctk.CTkFrame(self.tab_bkp, fg_color="transparent")
        name_row.pack(pady=6)
        self.bkp_name = ctk.CTkEntry(name_row, placeholder_text="Назва (для .backup і .rsc)", width=260)
        self.bkp_name.pack(side="left", padx=5)
        self.bkp_stamp = ctk.CTkCheckBox(name_row, text="Додати дату й час")
        self.bkp_stamp.select()
        self.bkp_stamp.pack(side="left", padx=10)
        self.bkp_btn = ctk.CTkButton(self.tab_bkp, text="Зробити повний Backup + Export зараз", height=40, command=self.run_backup)
        self.bkp_btn.pack(pady=10)
        self.styled_buttons = [self.bkp_btn, self.fw_refresh_btn, self.dev_refresh_btn, self.topo_refresh_btn, self.topo_reset_btn, self.tun_refresh_btn, self.fw_export_btn]

    # ---------- споживання трафіку ----------
    def _build_usage_page(self):
        self.mon_usage = ctk.CTkFrame(self.tab_mon, fg_color="transparent")      # показується кнопкою «Споживання трафіку»
        head = ctk.CTkFrame(self.mon_usage, fg_color="transparent")
        self._flow_frames.append(head)
        head.pack(fill="x", pady=(2, 4))
        self.usage_period = ctk.CTkSegmentedButton(head, values=list(tu.PERIODS), command=lambda v: self._render_usage())
        self.usage_period.set("День")
        self.usage_period.pack(side="left", padx=5)
        self.usage_iface_lbl = ctk.CTkLabel(head, text="", font=ui_font(13), text_color=_pair("muted"))
        self.usage_iface_lbl.pack(side="right", padx=8)
        self.usage_cards = StatRow(self.mon_usage, [
            ("day", "Сьогодні", ORANGE, "МБ", True),
            ("week", "Цей тиждень", "#F5C518", "МБ", True),
            ("month", "Цей місяць", "accent", "МБ", True),
            ("year", "Цей рік", CYAN, "МБ", True),
        ])
        self.usage_cards.pack(fill="x", pady=(2, 4))
        row = ctk.CTkFrame(self.mon_usage, fg_color="transparent")
        self._flow_frames.append(row)
        row.pack(fill="x", pady=(0, 2))
        ctk.CTkLabel(row, text="Обнулити лічильник:", font=ui_font(13), text_color=_pair("muted")).pack(side="left", padx=(8, 4))
        self.usage_reset_btns = []
        for kind in tu.KINDS:
            b = ctk.CTkButton(row, text=tu.KIND_TITLES[kind], width=88, height=28, fg_color="#7A7A7A", hover_color="#5A5A5A",
                              command=lambda k=kind: self.reset_usage_counter(k))
            b.pack(side="left", padx=3)
            self.usage_reset_btns.append(b)
        self.usage_clear_btn = ctk.CTkButton(row, text="Очистити історію", width=140, height=28, fg_color="#D9534F",
                                             hover_color="#B52B27", command=self.clear_usage_history)
        self.usage_clear_btn.pack(side="right", padx=5)
        self.usage_chart = TrafficChart(self.mon_usage)
        self.usage_chart.pack(fill="both", expand=True, padx=5, pady=(2, 0))
        self._render_usage()

    def _show_mon_view(self, value):
        self._mon_view = "usage" if value == "Споживання трафіку" else "live"
        self.mon_live.pack_forget()
        self.mon_usage.pack_forget()
        (self.mon_usage if self._mon_view == "usage" else self.mon_live).pack(fill="both", expand=True)
        self._wake_loops()
        if self._mon_view == "usage":
            self._render_usage()
        elif self.samples:
            self._redraw_charts()

    def _iface_changed(self, _value=None):
        self._render_usage()
        if self.is_connected:
            self._run_bg(self._usage_tick, self._usage_gen)

    def _current_iface(self):
        name = self.iface_menu.get()
        return None if name == "Спочатку підключіться" else name

    def _render_usage(self):
        iface = self._current_iface()
        st = self.usage["ifaces"].get(iface) if iface else None
        self.usage_iface_lbl.configure(text=f"Інтерфейс: {iface}" if iface else "Підключіться до роутера")
        now = time.time()
        if st is None:
            self.usage_cards.reset()
        else:
            for kind, (rx, tx) in tu.counter_totals(st, now).items():
                self.usage_cards.set(kind, tu.card_value(rx + tx), show_delta=False)
        if self._mon_view == "usage" and self._tab_is("Моніторинг"):
            items = tu.buckets(st, self.usage_period.get(), now) if st is not None else []
            self.usage_chart.update_data(items, "Немає даних. Підключіться до роутера.")

    # ---------- економне опитування: швидко лише для відкритої вкладки ----------
    BACKGROUND_SLOWDOWN = 5      # на прихованій вкладці цикл працює у стільки разів повільніше (події не губляться)

    def _tab_is(self, name):
        return self.tabs.get() == name

    def _monitor_visible(self):
        return self._tab_is("Моніторинг") and self._mon_view == "live"

    def _wake_loops(self):
        self._tab_gen += 1

    def _on_tab_changed(self, name):
        """Перехід на іншу вкладку: будимо цикли й одразу домальовуємо те, що не оновлювалось у прихованому вигляді."""
        self._wake_loops()
        if name == "Моніторинг":
            if self._mon_view == "live" and self.samples:
                self._redraw_charts()
            elif self._mon_view == "usage":
                self._render_usage()
        elif name == "Моніторинг Firewall":
            if self.fw_now:
                self._render_fw_analytics()
            if self.is_connected:
                threading.Thread(target=self._fetch_blocking, daemon=True).start()
        self._schedule_block_sync()

    def _nap(self, seconds, alive=lambda: True):
        """Пауза між опитуваннями; переривається, якщо цикл зупинили, відключилися чи змінили вкладку."""
        gen, end = self._tab_gen, time.time() + seconds
        while time.time() < end and alive() and self.is_connected and gen == self._tab_gen:
            time.sleep(0.2)

    def _interval(self, base, visible):
        return base if visible else base * self.BACKGROUND_SLOWDOWN

    def _start_usage_loop(self):
        self._usage_gen += 1
        threading.Thread(target=self._usage_loop, args=(self._usage_gen,), daemon=True).start()

    def _usage_loop(self, gen):
        time.sleep(1.5)                              # дати вікну встигнути вибрати інтерфейс після підключення
        while gen == self._usage_gen and self.is_connected:
            self._usage_tick(gen)
            for _ in range(10):
                if gen != self._usage_gen or not self.is_connected:
                    return
                time.sleep(1)

    def _usage_tick(self, gen):
        iface = self._current_iface()
        if not iface:
            return
        try:
            counters = self.mt.get_interface_counters(iface)
        except Exception as e:
            if not getattr(self, "_usage_err", False):
                self.log(f"Помилка читання лічильників {iface}: {e}")
            self._usage_err = True
            return
        self._usage_err = False
        if counters is not None:
            self.after(0, lambda: self._apply_usage(iface, counters, gen))

    def _apply_usage(self, iface, counters, gen):
        if gen != self._usage_gen:
            return
        router = counters["router_name"]
        if router != self.usage_router:              # інший роутер -> окремий файл
            self._save_usage()
            self.usage_router = router
            self.usage_file = tu.usage_path(router)
            self.usage = tu.load_usage(self.usage_file)
        now = time.time()
        tu.add_sample(tu.iface_state(self.usage, iface), counters["rx"], counters["tx"], now)
        if now - self._usage_saved > 30:
            self._save_usage()
        self._render_usage()

    def _save_usage(self):
        if self.usage_file:
            tu.save_usage(self.usage_file, self.usage)
            self._usage_saved = time.time()

    def reset_usage_counter(self, kind):
        iface = self._current_iface()
        if not iface:
            show_warning(self, "Помилка", "Спочатку підключіться до роутера!")
            return
        title = tu.KIND_TITLES[kind].lower()
        if confirm(self, "Обнулити лічильник", f"Обнулити лічильник за {title} для {iface}?\n"
                   "Історія на графіку збережеться.", ok_text="Обнулити"):
            tu.reset_counter(tu.iface_state(self.usage, iface), kind, time.time())
            self._save_usage()
            self._render_usage()

    def clear_usage_history(self):
        iface = self._current_iface()
        if not iface:
            show_warning(self, "Помилка", "Спочатку підключіться до роутера!")
            return
        if confirm(self, "Очистити історію", f"Стерти історію споживання трафіку для {iface}? "
                   "Це неможливо скасувати.", ok_text="Очистити"):
            tu.clear_history(tu.iface_state(self.usage, iface))
            self._save_usage()
            self._render_usage()

    def _build_log_area(self):
        # тонка межа над логами: потягніть вгору/вниз, щоб змінити висоту панелі (подвійний клік — розгорнути/звернути)
        self.log_box = ctk.CTkTextbox(self, height=self.settings["log_height"], corner_radius=10, font=ui_font(12))
        self.log_box.pack(side="bottom", fill="x", padx=15, pady=(2, 12))
        self.log_grip = tk.Frame(self, height=8, cursor="sb_v_double_arrow", bd=0)
        self.log_grip.pack(side="bottom", fill="x", padx=15, pady=(2, 0))
        for seq, func in (("<ButtonPress-1>", self._grip_press), ("<B1-Motion>", self._grip_drag),
                          ("<ButtonRelease-1>", self._grip_release), ("<Double-Button-1>", self._grip_toggle),
                          ("<Enter>", lambda e: self._style_grip(True)), ("<Leave>", lambda e: self._style_grip(False))):
            self.log_grip.bind(seq, func)
        self._style_grip(False)
        self.log("Готово до роботи.")

    # ---------- розміри вікон ----------
    def _save_settings(self):
        save_settings(self.settings)

    def _restore_window(self):
        """Відновлює розмір і положення головного вікна з минулого запуску (вписує в екран)."""
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        parsed = lp.parse_geometry(self.settings.get("window")) or (*lp.PRESETS["standard"], None, None)
        self.geometry(lp.fit_geometry(*parsed, sw, sh))
        if self.settings.get("maximized"):
            self.after(80, lambda: self._maximize(True))

    def _maximize(self, on):
        try:
            self.state("zoomed" if on else "normal")
        except Exception:
            try:
                self.attributes("-zoomed", bool(on))
            except Exception:
                pass

    def _is_maximized(self):
        try:
            return self.state() == "zoomed" or bool(self.attributes("-zoomed"))
        except Exception:
            return False

    def _on_close(self):
        try:
            if self._login_mode and self._main_geo:          # у вікні входу не затираємо збережений розмір головного вікна
                self.settings["maximized"] = self._main_geo[0]
                self.settings["window"] = lp.valid_window(self._main_geo[1]) or self.settings.get("window")
                self._save_settings()
                self._save_usage()
                self.destroy()
                return
            self.settings["maximized"] = self._is_maximized()
            if not self.settings["maximized"]:
                self.update_idletasks()
                geo = lp.valid_window(self.geometry())
                if geo:
                    self.settings["window"] = geo
            self._save_settings()
            self._save_usage()
        except Exception:
            pass
        self.destroy()

    def window_preset(self, name):
        if name == "max":
            self._maximize(not self._is_maximized())
        else:
            self._maximize(False)
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            w, h = lp.PRESETS[name]
            self.geometry(lp.fit_geometry(w, h, self.winfo_x(), self.winfo_y(), sw, sh))

    def _cap_log(self):
        """У низькому вікні панель логів не займає більше п'ятої частини висоти, щоб вкладкам лишалось місце."""
        try:
            wanted = self.settings["log_height"]
            cap = max(lp.LOG_MIN, int(self.winfo_height() * 0.2))
            h = min(wanted, cap)
            if abs(int(self.log_box.cget("height")) - h) > 1:
                self.log_box.configure(height=h)
        except Exception:
            pass

    def set_log_height(self, h, save=True):
        h = lp.clamp_int(h, lp.LOG_MIN, lp.max_log_height(max(self.winfo_height(), 700)), lp.LOG_DEFAULT)
        self.settings["log_height"] = h
        self.log_box.configure(height=h)
        if save:
            self._schedule_save()
        dlg = getattr(self, "_layout_dlg", None)
        try:
            if dlg is not None and dlg.winfo_exists():
                dlg.sync_log_height(h)
        except Exception:
            pass

    def _schedule_save(self):
        """Зберігає налаштування не частіше, ніж раз на 400 мс (слайдер і перетягування викликають багато разів)."""
        job = getattr(self, "_save_job", None)
        if job:
            try:
                self.after_cancel(job)
            except Exception:
                pass
        self._save_job = self.after(400, self._save_settings)

    def set_table_font(self, size):
        self.settings["table_font"] = lp.clamp_int(size, lp.FONT_MIN, lp.FONT_MAX, lp.FONT_DEFAULT)
        self._apply_fonts()
        self._schedule_save()

    def _apply_fonts(self):
        size = self.settings["table_font"]
        for box in (self.dev_table_box, self.tun_box, self.fw_history_box, self.fw_table_box):
            box.configure(font=mono_font(size))
        for box in (self.fw_blocking_box, self.log_box):
            box.configure(font=ui_font(size + 1))

    def reset_layout(self):
        self.settings["log_height"], self.settings["table_font"] = lp.LOG_DEFAULT, lp.FONT_DEFAULT
        self.settings["window"], self.settings["maximized"] = "", False
        self.size_memory.reset()
        self.log_box.configure(height=lp.LOG_DEFAULT)
        self._apply_fonts()
        self.window_preset("standard")
        self._save_settings()

    def open_layout(self):
        dlg = getattr(self, "_layout_dlg", None)
        try:
            if dlg is not None and dlg.winfo_exists():
                dlg.destroy()
        except Exception:
            pass
        self._layout_dlg = LayoutDialog(self, self)

    def _grip_press(self, e):
        self._grip_y0, self._grip_h0 = e.y_root, self.settings["log_height"]

    def _grip_drag(self, e):
        self.set_log_height(self._grip_h0 + (self._grip_y0 - e.y_root), save=False)

    def _grip_release(self, e):
        self._schedule_save()

    def _grip_toggle(self, e):
        big = lp.max_log_height(self.winfo_height()) // 2
        self.set_log_height(lp.LOG_DEFAULT if self.settings["log_height"] > lp.LOG_DEFAULT + 20 else big)

    def _style_grip(self, hover):
        color = self.accent_color if hover else (DARK["border"] if ctk.get_appearance_mode() == "Dark" else LIGHT["border"])
        bg = DARK["bg"] if ctk.get_appearance_mode() == "Dark" else LIGHT["bg"]
        self.log_grip.configure(bg=color if hover else bg)
        self.log_grip.update_idletasks()

    def _redraw_charts(self):
        """Живі графіки CPU і трафіку прибрано: дані показують картки. Метод лишився, щоб не ламати виклики."""

    def _apply_modern_theme(self):
        """Фон вікна й верхня панель беруть кольори поточної теми (день/ніч)."""
        self.configure(fg_color=_pair("bg"))
        self.top_frame.configure(fg_color=_pair("surface"))

    def _stat_rows(self):
        return (self.mon_cards, self.usage_cards, self.dev_cards, self.tun_cards, self.fw_cards, self.topology_view.cards)

    def _refresh_visuals(self):
        """Перемальовує все, що малюється вручну (бічна панель, картки, графіки, схема)."""
        fg, hover = accent_pair(self.settings["accent"], self.settings.get("custom_accent"))
        restyle(self, fg, hover)
        self.tabs.refresh()
        for row in self._stat_rows():
            row.apply_palette()
        for chart in (self.fw_chart,):
            chart.set_accent()
        self._redraw_charts()
        self.inet_panel.chart.redraw()
        self._render_fw_analytics()
        self._restore_dev_selection()
        self._restore_tun_selection(self._tun_rows())
        self._style_grip(False)
        self._render_usage()
        self.topology_view.redraw()

    def open_appearance(self):
        dlg = getattr(self, "_look_dlg", None)
        if dlg is not None:
            try:
                if dlg.winfo_exists():
                    dlg.destroy()            # завжди відкриваємо свіже вікно, щоб воно не лишалось «загубленим» під головним
            except Exception:
                pass
        self._look_dlg = AppearanceDialog(self, self.settings["theme"], self.settings["accent"],
                                          self.settings["custom_accent"], self.change_theme, self.change_accent,
                                          {"dark": self.settings.get("bg_dark", ""), "light": self.settings.get("bg_light", "")},
                                          self.change_background,
                                          {"buttons": self.settings.get("glass_buttons", 60), "tabs": self.settings.get("glass_tabs", 60)},
                                          self.change_glass)

    def change_glass(self, kind, value):
        """Прозорість скляних елементів: kind — 'buttons' (кнопки) або 'tabs' (вкладки й картки), value — 0…90 %."""
        set_glass(kind, value)
        self.settings["glass_buttons" if kind == "buttons" else "glass_tabs"] = get_glass(kind)
        self._schedule_save()
        self._refresh_visuals()

    def change_background(self, mode, color):
        """Колір фону для теми mode ('dark'/'light'): None — повернути стандартний. Застосовується до всіх вікон одразу."""
        mapping = apply_background(mode, color)
        self.settings["bg_dark" if mode == "dark" else "bg_light"] = color or ""
        save_settings(self.settings)
        recolor(self, mapping)
        self._apply_modern_theme()
        self._refresh_visuals()

    def change_theme(self, mode):
        ctk.set_appearance_mode(mode.lower())
        self.settings["theme"] = mode
        save_settings(self.settings)
        self._refresh_visuals()

    def change_accent(self, choice, custom_hex=None):
        if custom_hex:
            self.settings["custom_accent"] = custom_hex
        fg, hover = accent_pair(choice, self.settings.get("custom_accent"))
        set_accent(fg)
        self.accent_color = fg
        self.settings["accent"] = choice
        save_settings(self.settings)
        for btn in self.styled_buttons:
            btn.configure(fg_color=fg, hover_color=hover)
        if not self.is_connected:
            self.conn_btn.configure(fg_color=fg, hover_color=hover)
        if not self.monitoring_active:
            self.mon_btn.configure(fg_color=fg, hover_color=hover)
        if not self.fw_mon_active:
            self.fw_live_btn.configure(fg_color=fg, hover_color=hover)
        if not self.topo_live_active:
            self.topo_live_btn.configure(fg_color=fg, hover_color=hover)
        if not self.tun_live_active:
            self.tun_live_btn.configure(fg_color=fg, hover_color=hover)
        dlg = getattr(self, "_inet_dlg", None)
        if dlg is not None:
            try:
                if dlg.winfo_exists():
                    dlg.restyle()
            except Exception:
                pass
        self._refresh_visuals()

    def log(self, text):
        self.after(0, lambda: (self.log_box.insert("end", f"> {text}\n"), self.log_box.see("end")))

    def _run_bg(self, func, *args):
        if not self.is_connected:
            show_warning(self, "Помилка", "Спочатку підключіться до роутера!")
            return
        threading.Thread(target=func, args=args, daemon=True).start()

    # ---------- збережені підключення ----------
    def _refresh_profiles(self):
        """Оновлює випадаючий список збережених пристроїв."""
        self._profile_items = {profile_label(p): p for p in self.creds.list()}
        values = [PROFILE_PLACEHOLDER, *self._profile_items, PROFILE_MANAGE]
        self.profile_menu.configure(values=values)
        if self.profile_menu.get() not in values:
            self.profile_menu.set(PROFILE_PLACEHOLDER)

    def _autofill_last(self):
        """Якщо останній використаний пристрій збережено, одразу підставляємо його дані."""
        items = self.creds.list()
        if items:
            self._fill_profile(items[0])

    def _fill_profile(self, p):
        for entry, value in ((self.host_in, p["host"]), (self.user_in, p["username"]),
                             (self.pass_in, self.creds.get_password(p["host"], p["username"]))):
            entry.delete(0, "end")
            entry.insert(0, value)
        self.remember_chk.select()
        self.profile_menu.set(profile_label(p))

    def _profile_chosen(self, label):
        if label == PROFILE_MANAGE:
            self.profile_menu.set(PROFILE_PLACEHOLDER)
            dlg = getattr(self, "_profiles_dlg", None)
            try:
                if dlg is not None and dlg.winfo_exists():
                    dlg.destroy()
            except Exception:
                pass
            self._profiles_dlg = ProfilesDialog(self, self.creds, self._profiles_changed, self.size_memory)
        elif label in self._profile_items:
            self._fill_profile(self._profile_items[label])

    def _profiles_changed(self):
        self._refresh_profiles()
        if not self.creds.has(self.host_in.get().strip(), self.user_in.get().strip()):
            self.profile_menu.set(PROFILE_PLACEHOLDER)

    def _remember_after_connect(self, host, user, password, remember):
        """Після успішного підключення: зберегти пристрій або (якщо галочку зняли) забути його."""
        if remember:
            self.creds.save(host, user, password)
            if password and not self.creds.can_store_password:
                self.log("Шифрування паролів недоступне: збережено лише адресу й логін.")
        elif self.creds.has(host, user):
            self.creds.delete(host, user)
        self.after(0, self._refresh_profiles)

    def _ssl_toggled(self):
        """Галочка SSL перемикає стандартний порт API: 8728 <-> 8729 (власний порт не чіпаємо)."""
        current = self.port_in.get().strip()
        new = {True: {str(API_PORT): str(API_SSL_PORT)}, False: {str(API_SSL_PORT): str(API_PORT)}}[bool(self.ssl_chk.get())].get(current)
        if new:
            self.port_in.delete(0, "end")
            self.port_in.insert(0, new)

    def open_winbox(self):
        """Запускає WinBox (порт 8291) для адреси з верхнього рядка. Пароль вводиться у вікні WinBox."""
        host = self.host_in.get().strip()
        if not host:
            show_info(self, "WinBox", "Спочатку введіть IP роутера.")
            return
        exe = find_winbox(self.settings.get("winbox_path", ""))
        if not exe:
            show_info(self, "WinBox", "Не знайшов WinBox на цьому комп'ютері. Вкажіть файл winbox.exe або winbox64.exe "
                      "(завантажити його можна з mikrotik.com/download).")
            exe = filedialog.askopenfilename(title="Де лежить WinBox?", filetypes=[("WinBox", "*.exe")])
            if not exe:
                return
        try:
            subprocess.Popen(winbox_command(exe, host, self.user_in.get()))
        except OSError as e:
            show_error(self, "WinBox", f"Не вдалося запустити WinBox: {e}")
            return
        self.settings["winbox_path"] = exe
        save_settings(self.settings)
        self.log(f"Запущено WinBox для {host} (порт 8291). Введіть пароль у його вікні.")

    def toggle_conn(self):
        if not self.is_connected:
            threading.Thread(target=self._connect_worker, daemon=True).start()
        else:
            self.monitoring_active = False
            self.fw_mon_active = False
            self.topo_live_active = False
            self.topo_live_btn.configure(text="Автооновлення (3с)", fg_color=self.accent_color)
            self.topology_view.reset()
            self.tun_live_active = False
            self.tun_live_btn.configure(text="Автооновлення (5с)", fg_color=self.accent_color)
            self.tunnel_rows, self._tunnel_prev = [], None
            self.tun_cards.reset()
            self._render_tunnels()
            self._inet_gen += 1
            self._dev_gen += 1
            self._usage_gen += 1
            self._save_usage()
            self.inet_panel.reset()
            self.inet_samples.clear()
            self.mt.close()
            self.is_connected = False
            self.conn_btn.configure(text="Підключитись", fg_color=self.accent_color)
            self._set_login_mode(True)
            self.iface_menu.configure(values=["Спочатку підключіться"])
            self.iface_menu.set("Спочатку підключіться")
            self.info_lbl.configure(text=NO_ROUTER_TEXT)
            self._set_blocking_lines([])
            self.log("Відключено.")

    def _connect_worker(self):
        try:
            host, user, password = self.host_in.get(), self.user_in.get(), self.pass_in.get()
            remember = bool(self.remember_chk.get())
            use_ssl = bool(self.ssl_chk.get())
            port = parse_port(self.port_in.get(), API_SSL_PORT if use_ssl else API_PORT)
            if port is None:
                self.log("Некоректний порт: введіть число від 1 до 65535.")
                return
            problem = port_problem(port)
            if problem:
                self.log(problem)
                self.after(0, lambda: show_info(self, "Порт не підходить", problem))
                return
            self.mt.connect_all(host, user, password, api_port=port, use_ssl=use_ssl)
            ifaces = self.mt.get_interfaces()
            self.is_connected = True
            self._remember_after_connect(host, user, password, remember)
            self.settings["host"] = self.host_in.get().strip()
            self.settings["username"] = self.user_in.get().strip()
            self.settings["api_port"], self.settings["use_ssl"] = port, use_ssl
            save_settings(self.settings)
            self.after(0, lambda: (self.conn_btn.configure(text="Відключитись", fg_color="#D9534F"), self._set_login_mode(False, connected=True)))
            if ifaces:
                self.after(0, lambda: (self.iface_menu.configure(values=ifaces), self.iface_menu.set(ifaces[0])))
            self.after(0, self._autostart_monitoring)          # дані про завантаження показуються одразу після підключення
            self.log(f"Підключено до {self.host_in.get()}. Знайдено інтерфейсів: {len(ifaces)}")
            self._fetch_router_info()
            self._fetch_devices()
            self._fetch_topology()
            self._fetch_tunnels()
            self._fetch_fw_analytics()
            self._fetch_blocking(True)
            self._start_internet_loop()
            self._start_usage_loop()
            self._start_devices_loop()
        except Exception as e:
            hint = connection_hint(e, parse_port(self.port_in.get()) or API_PORT)
            self.log(f"Помилка підключення: {hint or e}")

    # ---------- інтернет ----------
    def _start_internet_loop(self):
        self._inet_gen += 1
        threading.Thread(target=self._internet_loop, args=(self._inet_gen,), daemon=True).start()

    def refresh_internet_now(self):
        """Кнопка «Перевірити зараз»: одразу перевіряє інтернет і пише в журнал програми, що відповів роутер."""
        if not self.is_connected:
            show_warning(self, "Помилка", "Спочатку підключіться до роутера!")
            return
        self.inet_panel.set_checking()
        gen = self._inet_gen
        self._run_bg(self._internet_check, gen, True)

    def _internet_check(self, gen, manual=False):
        try:
            status = self.mt.get_internet_status()
        except Exception as e:
            self.log(f"Помилка перевірки інтернету: {e}")
            self.after(0, self.inet_panel.done_checking)
            return
        self.after(0, lambda: self._apply_internet(status, gen, manual))

    INET_OK_PAUSE = 6          # с між перевірками, коли все гаразд
    INET_FAST_PAUSE = 2        # с після збою/зміни стану: швидко підтверджуємо відновлення чи зникнення

    def _internet_loop(self, gen):
        while gen == self._inet_gen and self.is_connected:
            self._internet_check(gen)
            pause = self.INET_FAST_PAUSE if self._inet_fast else self.INET_OK_PAUSE
            end = time.time() + pause
            while time.time() < end:                 # дрібні кроки: швидко реагуємо на відключення/«Перевірити зараз»
                if gen != self._inet_gen or not self.is_connected or self._inet_kick:
                    break
                time.sleep(0.25)
            self._inet_kick = False

    def _apply_internet(self, status, gen, manual=False):
        self.inet_panel.done_checking()
        if gen != self._inet_gen:                    # результат від старого підключення
            return
        self.inet_details = list(status.get("details", []))
        self._inet_fast = (not status["online"]) or inet.quality(status) < 2
        name = status["router_name"]
        if name != self.inet_router:                 # інший роутер -> окремий файл історії
            self.inet_router = name
            self.inet_file = inet.internet_path(name)
            self.inet_state = inet.load_state(self.inet_file)
            self.inet_samples.clear()
        now = time.time()
        had_events = bool(self.inet_state["events"])
        self.inet_state, changed = inet.record(self.inet_state, status["online"], now)
        if changed and had_events:
            self.log("Інтернет ВІДНОВЛЕНО." if status["online"] else f"Інтернет ЗНИК: {status['reason']}")
        if manual or (changed and not status["online"]):     # діагностика: що саме відповів роутер
            for line in status.get("details", []):
                self.log(line)
        if manual:
            self.log("Перевірка інтернету: " + ("є" if status["online"] else "НЕМАЄ — " + status["reason"]))
        if changed or now - self._inet_saved > 60:
            inet.save_state(self.inet_file, self.inet_state)
            self._inet_saved = now
        self.inet_samples.append((now, inet.quality(status)))
        self.inet_panel.set_status(status, self.inet_state, now)
        self.inet_panel.set_samples(self.inet_samples)

    def open_internet(self):
        dlg = getattr(self, "_inet_dlg", None)
        if dlg is not None:
            try:
                if dlg.winfo_exists():
                    dlg.destroy()
            except Exception:
                pass
        self._inet_dlg = InternetDialog(self, lambda: self.inet_state, self._load_router_logs,
                                        lambda: self.inet_details, self.size_memory)

    def _load_router_logs(self):
        if not self.is_connected:
            raise RuntimeError("немає підключення до роутера")
        return self.mt.get_router_logs()

    def _fetch_router_info(self, show_details=False):
        try:
            info = self.mt.get_router_info()
        except Exception as e:
            self.log(f"Помилка отримання інформації про роутер: {e}")
            return
        summary = "Роутер: " + format_router_summary(info)
        details = format_router_details(info)

        def update_ui():
            self.info_lbl.configure(text=summary)
            if show_details:
                show_info(self, "Інформація про роутер", details)
        self.after(0, update_ui)

    def show_router_details(self):
        self._run_bg(self._fetch_router_info, True)

    def _start_devices_loop(self):
        self._dev_gen += 1
        threading.Thread(target=self._devices_loop, args=(self._dev_gen,), daemon=True).start()

    def _devices_loop(self, gen):
        """Автооновлення списку пристроїв: 4 с на відкритій вкладці, рідше у фоні."""
        alive = lambda: gen == self._dev_gen
        self._nap(self._interval(4, self._tab_is("Підключені пристрої")), alive)
        while alive() and self.is_connected:
            self._fetch_devices()
            self._nap(self._interval(4, self._tab_is("Підключені пристрої")), alive)

    def refresh_devices(self):
        self._run_bg(self._fetch_devices)

    def _fetch_devices(self):
        try:
            all_devices = self.mt.get_connected_devices()
            devices = all_devices
            if bool(self.dev_only_online.get()):
                devices = [d for d in all_devices if d["state"] == "ONLINE"]
            online = sum(1 for d in all_devices if d["state"] == "ONLINE")
            counts = (len(all_devices), online, len(all_devices) - online)
            rows = build_rows(devices)
            by_ip = {d["ip"]: d for d in all_devices}
            self.after(0, lambda: self._show_devices(counts, rows, by_ip))
        except Exception as e:
            self.log(f"Помилка списку пристроїв: {e}")

    def _on_monitor_data(self, d):
        """Викликається в головному потоці: додає точку в історію й оновлює картки та графіки."""
        self.samples.append((time.time(), float(d["cpu"]), float(d["rx_mbps"]), float(d["tx_mbps"])))
        if self._monitor_visible():                   # прихований графік не малюємо — лише збираємо точки
            self._show_monitor_cards(d)
            self._redraw_charts()

    def _show_monitor_cards(self, d):
        self.mon_cards.set("cpu", float(d["cpu"]))
        self.mon_cards.set("ram", float(d["ram"]))
        self.mon_cards.set_detail("ram", detail_lines(d.get("ram_info")))
        if d.get("disk_info", {}).get("total"):
            self.mon_cards.set("disk", float(d["disk"]))
        self.mon_cards.set_detail("disk", detail_lines(d.get("disk_info")))

    def _show_devices(self, counts, rows, by_ip=None):
        if by_ip is not None:
            self._dev_by_ip = by_ip
        for key, value in zip(("total", "online", "offline"), counts):
            self.dev_cards.set(key, value)
        box = self.dev_table_box
        box.delete("1.0", "end")
        box.insert("end", build_header())
        for tag, text in rows:
            box.insert("end", DOT + " ", tag)
            box.insert("end", text + "\n")
        self._dev_rows = list(rows)
        self._restore_dev_selection()

    def refresh_topology_once(self):
        self._run_bg(self._fetch_topology)

    def toggle_topology_live(self):
        if not self.is_connected:
            show_warning(self, "Помилка", "Спочатку підключіться до роутера!")
            return
        self.topo_live_active = not self.topo_live_active
        if self.topo_live_active:
            self.topo_live_btn.configure(text="Зупинити авто", fg_color="#D9534F")
            threading.Thread(target=self._topology_loop, daemon=True).start()
        else:
            self.topo_live_btn.configure(text="Автооновлення (3с)", fg_color=self.accent_color)

    def _topology_loop(self):
        while self.topo_live_active and self.is_connected:
            self._fetch_topology()
            self._nap(self._interval(3, self._tab_is("Топологія")), lambda: self.topo_live_active)

    def _fetch_topology(self):
        try:
            snapshot = self.mt.get_network_snapshot()
        except Exception as e:
            self.log(f"Помилка топології: {e}")
            self.topo_live_active = False
            self.after(0, lambda: self.topo_live_btn.configure(text="Автооновлення (3с)", fg_color=self.accent_color))
            return
        self.after(0, lambda: self.topology_view.show_snapshot(snapshot))

    def refresh_tunnels_once(self):
        self._run_bg(self._fetch_tunnels)

    def toggle_tunnels_live(self):
        if not self.is_connected:
            show_warning(self, "Помилка", "Спочатку підключіться до роутера!")
            return
        self.tun_live_active = not self.tun_live_active
        if self.tun_live_active:
            self.tun_live_btn.configure(text="Зупинити авто", fg_color="#D9534F")
            threading.Thread(target=self._tunnels_loop, daemon=True).start()
        else:
            self.tun_live_btn.configure(text="Автооновлення (5с)", fg_color=self.accent_color)

    def _tunnels_loop(self):
        while self.tun_live_active and self.is_connected:
            self._fetch_tunnels()
            self._nap(self._interval(5, self._tab_is("VPN-тунелі")), lambda: self.tun_live_active)

    def _fetch_tunnels(self):
        try:
            rows = self.mt.get_tunnels_snapshot()
        except Exception as e:
            self.log(f"Помилка VPN-тунелів: {e}")
            self.tun_live_active = False
            self.after(0, lambda: self.tun_live_btn.configure(text="Автооновлення (5с)", fg_color=self.accent_color))
            return
        self.after(0, lambda: self._show_tunnels(rows))

    def _show_tunnels(self, rows):
        for _kind, text in diff_tunnels(self._tunnel_prev, rows):
            self.log(f"VPN: {text}")
        self._tunnel_prev = rows
        self.tunnel_rows = rows
        counts = count_states(rows)
        for key in ("total", "online", "offline"):
            self.tun_cards.set(key, counts[key])
        self._render_tunnels()

    def _render_tunnels(self):
        """Малює таблицю з уже отриманих рядків (без запиту до роутера) з урахуванням фільтра протоколу."""
        box = self.tun_box
        box.delete("1.0", "end")
        rows = filter_rows(self.tunnel_rows, self.tun_filter.get())
        if not rows:
            box.insert("end", "Тунелів не знайдено. Підключіться до роутера й натисніть «Оновити зараз».\n"
                              "(WireGuard є лише в RouterOS 7; L2TP показує активні сесії та клієнтські інтерфейси.)")
            return
        box.insert("end", "  " + TUNNEL_HEADER + "\n" + "-" * 160 + "\n")
        for r in rows:
            box.insert("end", "● ", row_tag(r))
            box.insert("end", row_text(r) + "\n")
        self._restore_tun_selection(rows)

    # ---------- вибір рядка й пінг ----------
    HEADER_LINES = 2                                  # у таблицях зверху заголовок і роздільник

    @staticmethod
    def _line_at(box, event):
        try:
            return int(box._textbox.index(f"@{event.x},{event.y}").split(".")[0])
        except Exception:
            return 0

    @staticmethod
    def _mark_line(box, line):
        """Підсвічує один рядок таблиці (line=0 — зняти підсвітку)."""
        t = box._textbox
        t.tag_config("sel_row", background="#4A3A2E" if ctk.get_appearance_mode() == "Dark" else "#FFD9BF")
        t.tag_remove("sel_row", "1.0", "end")
        if line:
            t.tag_add("sel_row", f"{line}.0", f"{line}.end+1c")
            t.tag_lower("sel_row")

    def _dev_click(self, event):
        box = self.dev_table_box
        line = self._line_at(box, event)
        t = device_target(box.get(f"{line}.0", f"{line}.end")) if line > self.HEADER_LINES else None
        self.dev_sel_ip = t["host"] if t else None
        self._mark_line(box, line if t else 0)

    def _restore_dev_selection(self):
        line = 0
        for i, (_tag, text) in enumerate(self._dev_rows):
            t = device_target(text)
            if t and t["host"] == self.dev_sel_ip:
                line = self.HEADER_LINES + 1 + i
        self._mark_line(self.dev_table_box, line)

    def _tun_rows(self):
        return filter_rows(self.tunnel_rows, self.tun_filter.get())

    def _tun_click(self, event):
        line = self._line_at(self.tun_box, event)
        rows = self._tun_rows()
        i = line - self.HEADER_LINES - 1
        if 0 <= i < len(rows):
            self.tun_sel_key = rows[i]["key"]
            self._mark_line(self.tun_box, line)
        else:
            self.tun_sel_key = None
            self._mark_line(self.tun_box, 0)

    def _restore_tun_selection(self, rows):
        line = 0
        for i, r in enumerate(rows):
            if r["key"] == self.tun_sel_key:
                line = self.HEADER_LINES + 1 + i
        self._mark_line(self.tun_box, line)

    def _open_ping(self, title, targets, count):
        if not self.is_connected:
            show_warning(self, "Помилка", "Спочатку підключіться до роутера!")
            return
        if not targets:
            show_info(self, "Пінг", "Немає адрес для пінгу.")
            return
        old = getattr(self, "_ping_dlg", None)
        if old is not None:
            try:
                if old.winfo_exists():
                    old.close()
            except Exception:
                pass
        self._ping_dlg = PingDialog(self, title, targets, lambda host: self.mt.ping_host(host, count), self.size_memory)

    # ---------- дії над вибраним клієнтом: перепідключення й розбудження ----------

    def _selected_client(self, title):
        """Запис вибраного в таблиці пристрою (ip, mac, інтерфейс) або None з поясненням."""
        if not self.dev_sel_ip:
            show_info(self, title, "Спочатку клікніть на рядок пристрою в таблиці.")
            return None
        device = self._dev_by_ip.get(self.dev_sel_ip)
        if device is None:
            show_info(self, title, "Немає даних про цей пристрій. Натисніть «Оновити список пристроїв».")
            return None
        return device

    def reconnect_selected_device(self):
        device = self._selected_client("Перепідключення")
        if device is None:
            return
        if not confirm(self, "Перепідключити клієнта",
                       f"Відключити {device_title(device)} від мережі?\n\nWi-Fi клієнт підключиться знову сам за кілька секунд. "
                       "Дротовий клієнт отримає адресу заново й на мить втратить з'єднання.",
                       ok_text="Перепідключити"):
            return
        self._run_bg(self._client_action, "Перепідключення", device, False)

    def wake_selected_device(self):
        device = self._selected_client("Wake-on-LAN")
        if device is None:
            return
        self._run_bg(self._client_action, "Wake-on-LAN", device, True)

    def reboot_selected_router(self):
        """Фізичне перезавантаження вибраного пристрою, якщо це MikroTik: окреме підключення за його логіном і паролем."""
        title = "Перезавантаження роутера"
        device = self._selected_client(title)
        if device is None:
            return
        ip = device["ip"]
        user, password = "admin", ""
        if self.mt.host == ip and self.mt.username:                      # це роутер, до якого ми підключені
            user, password = self.mt.username, self.mt.password or ""
        else:
            saved = saved_login(self.creds.list(), ip)
            if saved:
                user, password = saved, self.creds.get_password(ip, saved)
        if not confirm(self, title, f"ПЕРЕЗАВАНТАЖИТИ роутер {device_title(device)}?\n\nВін буде недоступний близько хвилини, "
                       "а всі клієнти за ним залишаться без мережі.", ok_text="Далі", kind="warning"):
            return
        login = (user, password) if password else ask_login(self, ip, user, password)
        if not login:
            return
        self.log(f"{title}: надсилаю команду на {ip}...")
        threading.Thread(target=self._reboot_worker, args=(title, device, *login), daemon=True).start()

    def _reboot_worker(self, title, device, user, password):
        res = reboot_router(device["ip"], user, password)
        self.log(f"{title} {device_title(device)}: {res['message']}")
        self.after(0, lambda: (show_info if res["ok"] else show_warning)(self, title, res["message"]))

    def _client_action(self, title, device, wake):
        """Виконується у фоні: дію робить роутер, результат показуємо в головному потоці."""
        if wake:
            res = self.mt.wake_client(device.get("mac"), device.get("interface"))
        else:
            res = self.mt.reconnect_client(device.get("ip"), device.get("mac"))
        self.log(f"{title} {device_title(device)}: {res['message']}")

        def show():
            (show_info if res["ok"] else show_warning)(self, title, res["message"])
            if res["ok"] and not wake:
                self.after(4000, self.refresh_devices)        # оновлюємо таблицю, коли клієнт устигне підключитися
        self.after(0, show)

    def ping_selected_device(self):
        if not self.dev_sel_ip:
            show_info(self, "Пінг", "Спочатку клікніть на рядок пристрою в таблиці.")
            return
        label = next((t["label"] for t in device_targets(self._dev_rows, only_online=False)
                      if t["host"] == self.dev_sel_ip), self.dev_sel_ip)
        self._open_ping("Пінг пристрою", [{"host": self.dev_sel_ip, "label": label}], 4)

    def ping_all_devices(self):
        self._open_ping("Пінг усіх онлайн-пристроїв", device_targets(self._dev_rows), 2)

    def ping_selected_tunnel(self):
        row = next((r for r in self.tunnel_rows if r["key"] == self.tun_sel_key), None)
        if row is None:
            show_info(self, "Пінг", "Спочатку клікніть на рядок тунелю в таблиці.")
            return
        targets = tunnel_targets(row)
        if not targets:
            show_info(self, "Пінг", "У цього тунелю немає адреси, яку можна пінгувати.")
            return
        self._open_ping("Пінг тунелю", targets, 4)

    def ping_all_tunnels(self):
        self._open_ping("Пінг усіх онлайн-тунелів", tunnel_targets_all(self._tun_rows()), 2)

    def block_selected_device(self):
        ip = self.dev_block_ip.get().strip()
        if not ip:
            show_warning(self, "Увага", "Введіть IP-адресу пристрою!")
            return
        self._run_bg(lambda: (self.mt.add_firewall_block(ip, comment="Blocked from Devices tab"), self.log(f"Пристрій {ip} додано у PY_BLOCKLIST."), self.after(0, lambda: self.dev_block_ip.delete(0, "end"))))

    def _autostart_monitoring(self):
        if self.is_connected and not self.monitoring_active:
            self.toggle_monitoring()

    def toggle_monitoring(self):
        if not self.is_connected:
            show_warning(self, "Помилка", "Спочатку підключіться до роутера!")
            return
        self.monitoring_active = not self.monitoring_active
        if self.monitoring_active:
            self.mon_btn.configure(text="Зупинити оновлення", fg_color="#D9534F")
            threading.Thread(target=self._monitor_loop, daemon=True).start()
        else:
            self.mon_btn.configure(text="Запустити оновлення (2с)", fg_color=self.accent_color)

    def _monitor_loop(self):
        while self.monitoring_active and self.is_connected:
            try:
                d = self.mt.get_monitoring_data(self.iface_menu.get())
                self.after(0, lambda d=d: self._on_monitor_data(d))
            except Exception as e:
                self.log(f"Помилка моніторингу: {e}")
                self.monitoring_active = False
                self.after(0, lambda: self.mon_btn.configure(text="Запустити оновлення (2с)", fg_color=self.accent_color))
                break
            self._nap(self._interval(2, self._monitor_visible()), lambda: self.monitoring_active)

    def refresh_fw_once(self):
        self._run_bg(self._fetch_fw_stats)
        self._run_bg(self._fetch_blocking, True)

    def toggle_fw_live(self):
        if not self.is_connected:
            show_warning(self, "Помилка", "Спочатку підключіться до роутера!")
            return
        self.fw_mon_active = not self.fw_mon_active
        if self.fw_mon_active:
            self.fw_live_btn.configure(text="Зупинити авто", fg_color="#D9534F")
            threading.Thread(target=self._fw_live_loop, daemon=True).start()
        else:
            self.fw_live_btn.configure(text="Автооновлення (2с)", fg_color=self.accent_color)

    def _fw_live_loop(self):
        while self.fw_mon_active and self.is_connected:
            visible = self._tab_is("Моніторинг Firewall")
            if visible:
                self._fetch_fw_stats()                # таблиця правил + аналітика
            else:
                self._fetch_fw_analytics()            # лише аналітика: історія для графіків не переривається
            self._nap(self._interval(2, visible), lambda: self.fw_mon_active)

    def _fetch_fw_stats(self):
        table = self.fw_table_menu.get()
        try:
            data = self.mt.get_firewall_stats(table)
            summary = f"Активних з'єднань: {data['total_connections']}  |  У списку PY_BLOCKLIST: {data['blocked_ips_count']}  |  Таблиця: {table.upper()}"
            rows = []
            for r in data["rules"]:
                proto_port = f"{r['protocol']}:{r['dst_port']}" if r['dst_port'] else str(r['protocol'])
                rows.append([r["num"], "OFF" if r["disabled"] else "ON", r["chain"], r["action"], proto_port, r["packets"], r["mb"], r["comment"]])
            lines = [line + "\n" for line in format_table(["#", "ST", "CHAIN", "ACTION", "PROTO/PORT", "PACKETS", "TRAFFIC (MB)", "COMMENT"],
                                                          rows, right=(5, 6))]          # ширина колонок підбирається за вмістом
            self.after(0, lambda: (self.fw_summary_lbl.configure(text=summary), self.fw_table_box.delete("1.0", "end"), self.fw_table_box.insert("end", "".join(lines))))
            self._fetch_fw_analytics()
        except Exception as e:
            self.log(f"Помилка моніторингу Firewall: {e}")
            self.fw_mon_active = False
            self.after(0, lambda: self.fw_live_btn.configure(text="Автооновлення (2с)", fg_color=self.accent_color))

    # ------------------------------------------------------------ аналітика блокувань

    def _show_fw_view(self, name):
        frames = {"Аналітика": self.fw_analytics_frame, "Історія": self.fw_history_frame, "Правила": self.fw_rules_frame}
        for frame in frames.values():
            frame.pack_forget()
        frames[name].pack(fill="both", expand=True)
        self._schedule_block_sync()

    def _fetch_blocking(self, force=False):
        """Читає DNS/NAT/filter/log для панелі «Блокування», не частіше ніж раз на 10 с."""
        if not force and time.time() - self._blocking_at < 10:
            return
        self._blocking_at = time.time()
        try:
            lines = fw_blocking.render(fw_blocking.analyze(self.mt.get_blocking_snapshot()))
        except Exception as e:
            self._blocking_at = 0.0
            self.log(f"Помилка читання блокувань: {e}")
            return
        self.after(0, lambda: self._set_blocking_lines(lines))

    def _set_blocking_lines(self, lines):
        self._blocking_lines = lines
        self._show_blocking()

    def _show_blocking(self):
        """Малює панель: перевірки блокувань + правила, що реально працюють. Не чіпає текст, якщо він не змінився (щоб не збивати прокрутку)."""
        top = self.fw_now[1] if self.fw_now else []
        lines = (self._blocking_lines or [("text", "Підключіться до роутера: тут з'являться обхід DNS, логування й address-list.")])
        if self._blocking_lines:
            lines = lines + fw_blocking.render_top_rules(top)
        if lines == self._blocking_shown:
            return
        self._blocking_shown = lines
        box = self.fw_blocking_box
        tb = box._textbox
        tb.tag_config("head", foreground=self.accent_color)
        for tag, color in (("ok", GOOD), ("warn", ORANGE), ("bad", BAD)):
            tb.tag_config(tag, foreground=color)
        y = tb.yview()[0]
        box.configure(state="normal")
        box.delete("1.0", "end")
        for style, text in lines:
            tb.insert("end", text + "\n", style if style in ("head", "ok", "warn", "bad") else ())
        box.configure(state="disabled")
        tb.yview_moveto(y)

    def _schedule_block_sync(self):
        if getattr(self, "_sync_job", 1) is None:               # до створення панелі (під час побудови вкладок) нічого не робимо
            self._sync_job = self.after(60, self._sync_block_panel)

    def _sync_block_panel(self):
        """Панель «Блокування» лежить над правою колонкою Аналітики й тягнеться донизу вікна; панель логів стає вужчою."""
        self._sync_job = None
        try:
            show = self._tab_is("Моніторинг Firewall") and self.fw_view.get() == "Аналітика"
            if show:
                self.update_idletasks()
                page = self.tab_fw_mon                                   # панель лежить усередині сторінки — кути завжди закруглені
                x = self.fw_right.winfo_rootx() - page.winfo_rootx()
                y = self.fw_right.winfo_rooty() - page.winfo_rooty()
                w, h = self.fw_right.winfo_width(), page.winfo_height() - y - 12
                if w < 100 or h < 100:
                    return
                self.fw_block_panel.configure(width=w, height=h)       # розмір у customtkinter задається через configure
                self.fw_block_panel.place(x=x, y=y)
                self.fw_block_panel.lift()
                right = 15
            else:
                self.fw_block_panel.place_forget()
                right = 15
            for widget in (self.log_box, self.log_grip):
                widget.pack_configure(padx=(15, right))
        except Exception:
            pass

    def _wan_names_changed(self):
        text = self.wan_in.get().strip()
        if text and text != self.settings.get("wan_names"):
            self.settings["wan_names"] = text
            save_settings(self.settings)
            self._render_fw_analytics()

    def _fetch_fw_analytics(self):
        """Читає дані роутера (у фоновому потоці), а підрахунок і малювання робить у головному."""
        try:
            data = self.mt.get_firewall_analytics()
        except Exception as e:
            self.log(f"Помилка аналітики Firewall: {e}")
            return
        self.after(0, lambda: self._apply_fw_analytics(data))

    def _apply_fw_analytics(self, data):
        name = data["router_name"]
        if name != self.fw_router:            # інший роутер -> окремий файл історії
            self.fw_router = name
            self.fw_history_file = history_path(name)
            self.fw_samples = load_history(self.fw_history_file)
            self.fw_ips_base = load_baseline(baseline_path(name))
        totals, top = summarize_rules(data["rules"], parse_names(self.wan_in.get()))
        lists = summarize_address_lists(data["address_list"])
        self.fw_now = (totals, top, lists)
        if self._fw_ips_reset_pending:                # скидання натиснули до першого знімка
            self._fw_ips_reset_pending = False
            self._set_fw_ips_baseline()
        now = time.time()
        if should_store(self.fw_samples, now):
            self.fw_samples = add_sample(self.fw_samples, build_sample(now, totals, lists["total"]), now)
            save_history(self.fw_history_file, self.fw_samples)
        if self._tab_is("Моніторинг Firewall"):      # на прихованій вкладці графік не малюємо
            self._render_fw_analytics()

    def _fw_window(self):
        """Різниці історії за обраний період і крок групування для таблиці/графіка."""
        seconds = FW_PERIODS[self.fw_period.get()]
        ds = deltas(self.fw_samples)
        if seconds:
            ds = window_deltas(ds, time.time() - seconds)
        step = {3600: 300, 86400: 3600, 604800: 21600}.get(seconds, 3600)
        return ds, group_by(ds, step)

    @staticmethod
    def _fmt_time(ts):
        return time.strftime("%d.%m %H:%M", time.localtime(ts))

    def _render_fw_analytics(self):
        ds, grouped = self._fw_window()
        if self.fw_now:
            totals, top, lists = self.fw_now
        else:
            totals, top, lists = None, [], summarize_address_lists([])
        cumulative = FW_PERIODS[self.fw_period.get()] is None
        shown = totals if (cumulative and totals) else sum_window(ds)
        for key in ("wan", "invalid", "input", "forward", "output"):
            self.fw_cards.set(key, shown[key] if (totals or ds) else None)
        if self.fw_now and self.fw_ips_base is not None:
            self.fw_cards.set_title("ips", "Нові IP-порушники")
            self.fw_cards.set("ips", count_new_offenders(lists, self.fw_ips_base))
        else:
            self.fw_cards.set_title("ips", "IP-порушники")
            self.fw_cards.set("ips", lists["total"] if self.fw_now else None)

        self.fw_chart.update_data([d["t"] for d in ds],
                                  {"wan": [d["wan"] for d in ds], "rest": [d["total"] - d["wan"] for d in ds]})
        self._show_blocking()

        head = f"{'ЧАС':<12} | {'WAN':>9} | {'INVALID':>9} | {'INPUT':>9} | {'FORWARD':>9} | {'OUTPUT':>9} | {'УСЬОГО':>9} | IP У СПИСКАХ"
        rows = [head, "-" * len(head)]
        for b in reversed(grouped):
            rows.append(f"{self._fmt_time(b['t']):<12} | {b['wan']:>9} | {b['invalid']:>9} | {b['input']:>9} | "
                        f"{b['forward']:>9} | {b['output']:>9} | {b['total']:>9} | {b['ips']}")
        if not grouped:
            rows.append("Історії за цей період ще немає. Увімкніть «Автооновлення» на цій вкладці й залиште програму працювати.")
        self._set_box(self.fw_history_box, "\n".join(rows))

    @staticmethod
    def _set_box(box, text):
        box.delete("1.0", "end")
        box.insert("end", text)

    def export_fw_history(self):
        _ds, grouped = self._fw_window()
        if not grouped:
            show_warning(self, "Увага", "Немає історії для експорту за обраний період.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="firewall_history.csv",
                                            filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                f.write(history_to_csv(grouped, self._fmt_time))
            self.log(f"Історію блокувань експортовано: {path}")
        except OSError as e:
            show_warning(self, "Помилка", f"Не вдалося записати файл: {e}")

    def clear_fw_history(self):
        if not self.fw_history_file:
            show_warning(self, "Увага", "Спочатку підключіться до роутера.")
            return
        if confirm(self, "Очистити історію?", "Усі збережені знімки лічильників цього роутера буде видалено. Продовжити?",
                   ok_text="Очистити"):
            clear_history(self.fw_history_file)
            self.fw_samples = []
            self._render_fw_analytics()
            self.log("Історію блокувань очищено.")

    def run_fw_reset(self):
        """Одна кнопка скидає все: лічильники filter/nat/mangle/raw і відлік «IP-порушників»."""
        if not self.is_connected:
            show_warning(self, "Помилка", "Спочатку підключіться до роутера!")
            return

        def work():
            done, failed = self.mt.reset_all_firewall_counters()
            if done:
                self.log("Лічильники скинуто: " + ", ".join(t.upper() for t in done) + ".")
            for table, err in failed.items():
                self.log(f"Не вдалося скинути {table.upper()}: {err}")
            self.after(0, self._reset_fw_ips)
            self._fetch_fw_stats()
            self._fetch_fw_analytics()
        self._run_bg(work)

    def _reset_fw_ips(self):
        """«IP-порушники» — це записи address-list, а не лічильник роутера, тож скидаємо їх відліком:
        запам'ятовуємо поточних порушників і далі показуємо лише нових."""
        if self.fw_now and self.fw_router:
            self._set_fw_ips_baseline()
        else:
            self._fw_ips_reset_pending = True

    def _set_fw_ips_baseline(self):
        self.fw_ips_base = offender_keys(self.fw_now[2])
        save_baseline(baseline_path(self.fw_router), self.fw_ips_base)
        self.log(f"IP-порушники: відлік почато заново (до скидання було {len(self.fw_ips_base)}).")
        if self._tab_is("Моніторинг Firewall"):
            self._render_fw_analytics()


    def run_backup(self):
        name = self.bkp_name.get().strip()
        add_stamp = bool(self.bkp_stamp.get())
        try:
            build_backup_name("check", name, add_stamp)
        except ValueError as e:
            show_warning(self, "Увага", str(e))
            return
        self._run_bg(self._worker_backup, name, add_stamp)

    def _worker_backup(self, custom_name, add_stamp):
        try:
            self.log("Створення бекапів...")
            folder, name = self.mt.create_and_download_backup(name=custom_name, add_timestamp=add_stamp)
            self.log(f"Збережено {name} в: {folder}")
        except Exception as e:
            self.log(f"Помилка бекапу: {e}")


if __name__ == "__main__":
    # Підхоплюємо дані зі старих версій (файли поруч із програмою)
    migrate_legacy(os.getcwd())
    if getattr(sys, "frozen", False):
        migrate_legacy(os.path.dirname(sys.executable))
    app = FullMikroTikApp()
    app.mainloop()
