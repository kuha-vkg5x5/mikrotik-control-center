import time, threading
from collections import deque
import customtkinter as ctk
from tkinter import filedialog
from dialogs import show_info, show_warning
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from core_mikrotik import MikroTikManager, validate_ip, build_backup_name
from auth_lock import check_login
from settings import load_settings, save_settings
from resources import set_window_icon
from ui_style import round_widgets
from ui_theme import ACCENT_COLORS, DARK, LIGHT, VIOLET, CYAN, ORANGE, GOOD, BAD, palette
from stat_cards import StatRow
from topology_view import TopologyView
from devices_view import DOT, ONLINE_COLOR, OFFLINE_COLOR, build_header, build_rows, build_summary
from router_info import format_router_summary, format_router_details

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


def _pair(key):
    """(світла, темна) пара кольорів для customtkinter: тема перемикається сама."""
    return (LIGHT[key], DARK[key])

NO_ROUTER_TEXT = "Роутер: не підключено"


class FullMikroTikApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        set_window_icon(self)
        self.title("MikroTik Control Center v4 (Live Graphs)")
        self.geometry("1160x800")
        self.settings = load_settings()
        ctk.set_appearance_mode(self.settings["theme"].lower())
        self.mt = MikroTikManager()
        self.is_connected = False
        self.monitoring_active = False
        self.fw_mon_active = False
        self.topo_live_active = False
        self.accent_color = VIOLET
        self.max_points = 30
        self.cpu_hist = deque([0] * 30, maxlen=30)
        self.rx_hist = deque([0.0] * 30, maxlen=30)
        self.tx_hist = deque([0.0] * 30, maxlen=30)
        self._build_top_bar()
        self._build_info_bar()
        self._build_tabs()
        self.styled_buttons.append(self.info_btn)
        self._build_log_area()
        self._apply_modern_theme()
        round_widgets(self)
        self.theme_menu.set(self.settings["theme"])
        self.color_menu.set(self.settings["accent"])
        self.change_accent(self.settings["accent"])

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
        self.conn_btn = ctk.CTkButton(top, text="Підключитись", width=115, command=self.toggle_conn)
        self.conn_btn.pack(side="left", padx=8)
        self.theme_menu = ctk.CTkOptionMenu(top, values=["Dark", "Light", "System"], width=85, command=self.change_theme)
        self.theme_menu.pack(side="right", padx=5)
        self.color_menu = ctk.CTkOptionMenu(top, values=list(ACCENT_COLORS), width=125, command=self.change_accent)
        self.color_menu.pack(side="right", padx=5)

    def _build_info_bar(self):
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=15, pady=(0, 2))
        self.info_lbl = ctk.CTkLabel(bar, text=NO_ROUTER_TEXT, font=("Segoe UI", 12), anchor="w")
        self.info_lbl.pack(side="left", padx=5)
        self.info_btn = ctk.CTkButton(bar, text="Детальніше", width=100, height=24, command=self.show_router_details)
        self.info_btn.pack(side="right", padx=5)

    def _build_tabs(self):
        self.tabs = ctk.CTkTabview(self, height=430, corner_radius=10)
        self.tabs.pack(fill="x", padx=15, pady=4)
        self.tab_mon = self.tabs.add("Моніторинг")
        self.tab_dev = self.tabs.add("Підключені пристрої")
        self.tab_topo = self.tabs.add("Топологія")
        self.tab_fw_mon = self.tabs.add("Моніторинг Firewall")
        self.tab_deploy = self.tabs.add("Заливка конфігу")
        self.tab_net = self.tabs.add("Firewall / VPN / Queues")
        self.tab_bkp = self.tabs.add("Резервні копії")

        mon_top = ctk.CTkFrame(self.tab_mon, fg_color="transparent")
        mon_top.pack(fill="x", pady=4)
        self.iface_menu = ctk.CTkOptionMenu(mon_top, values=["Спочатку підключіться"], width=190)
        self.iface_menu.pack(side="left", padx=5)
        self.mon_btn = ctk.CTkButton(mon_top, text="Запустити графіки (2с)", width=180, command=self.toggle_monitoring)
        self.mon_btn.pack(side="left", padx=5)
        self.mon_cards = StatRow(self.tab_mon, [
            ("cpu", "CPU", ORANGE, "%", False),
            ("ram", "RAM", "#F5C518", "%", False),
            ("rx", "RX Download", VIOLET, "Mbps", True),
            ("tx", "TX Upload", CYAN, "Mbps", True),
        ])
        self.mon_cards.pack(fill="x", pady=(2, 4))

        self.fig = Figure(figsize=(8.8, 3.2), dpi=100, facecolor="#14141B")
        self.ax_cpu = self.fig.add_subplot(211)
        self.ax_net = self.fig.add_subplot(212)
        self.fig.subplots_adjust(left=0.07, right=0.98, top=0.90, bottom=0.10, hspace=0.42)
        self.canvas = FigureCanvasTkAgg(self.fig, master=self.tab_mon)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=5, pady=4)
        self._redraw_charts()
        dev_ctrl = ctk.CTkFrame(self.tab_dev, fg_color="transparent")
        dev_ctrl.pack(fill="x", pady=5)
        self.dev_refresh_btn = ctk.CTkButton(dev_ctrl, text="Оновити список пристроїв", width=180, command=self.refresh_devices)
        self.dev_refresh_btn.pack(side="left", padx=5)
        self.dev_only_online = ctk.CTkCheckBox(dev_ctrl, text="Тільки ONLINE", command=self.refresh_devices)
        self.dev_only_online.pack(side="left", padx=10)
        self.dev_block_btn = ctk.CTkButton(dev_ctrl, text="Заблокувати IP", width=120, fg_color="#D9534F", hover_color="#B52B27", command=self.block_selected_device)
        self.dev_block_btn.pack(side="right", padx=5)
        self.dev_block_ip = ctk.CTkEntry(dev_ctrl, placeholder_text="IP для блокування", width=150)
        self.dev_block_ip.pack(side="right", padx=5)
        self.dev_cards = StatRow(self.tab_dev, [
            ("total", "Всього пристроїв", VIOLET, "", True),
            ("online", "Онлайн", GOOD, "", True),
            ("offline", "Офлайн", BAD, "", False),
        ])
        self.dev_cards.pack(fill="x", pady=(2, 4))
        self.dev_table_box = ctk.CTkTextbox(self.tab_dev, height=230, font=("Consolas", 11))
        self.dev_table_box.pack(fill="both", expand=True, padx=5, pady=4)
        self.dev_table_box.tag_config("online", foreground=ONLINE_COLOR)
        self.dev_table_box.tag_config("offline", foreground=OFFLINE_COLOR)

        topo_ctrl = ctk.CTkFrame(self.tab_topo, fg_color="transparent")
        topo_ctrl.pack(fill="x", pady=5)
        self.topo_refresh_btn = ctk.CTkButton(topo_ctrl, text="Оновити зараз", width=120, command=self.refresh_topology_once)
        self.topo_refresh_btn.pack(side="left", padx=5)
        self.topo_live_btn = ctk.CTkButton(topo_ctrl, text="Автооновлення (3с)", width=150, command=self.toggle_topology_live)
        self.topo_live_btn.pack(side="left", padx=5)
        self.topology_view = TopologyView(self.tab_topo)
        self.topology_view.pack(fill="both", expand=True)

        fw_ctrl = ctk.CTkFrame(self.tab_fw_mon, fg_color="transparent")
        fw_ctrl.pack(fill="x", pady=5)
        self.fw_table_menu = ctk.CTkOptionMenu(fw_ctrl, values=["filter", "nat", "mangle", "raw"], width=110)
        self.fw_table_menu.pack(side="left", padx=5)
        self.fw_refresh_btn = ctk.CTkButton(fw_ctrl, text="Оновити зараз", width=120, command=self.refresh_fw_once)
        self.fw_refresh_btn.pack(side="left", padx=5)
        self.fw_live_btn = ctk.CTkButton(fw_ctrl, text="Автооновлення (2с)", width=150, command=self.toggle_fw_live)
        self.fw_live_btn.pack(side="left", padx=5)
        self.fw_reset_btn = ctk.CTkButton(fw_ctrl, text="Скинути лічильники", width=140, fg_color="#7A7A7A", hover_color="#5A5A5A", command=self.run_fw_reset)
        self.fw_reset_btn.pack(side="right", padx=5)
        self.fw_summary_lbl = ctk.CTkLabel(self.tab_fw_mon, text="Активних з'єднань: -  |  У списку PY_BLOCKLIST: -", font=("Segoe UI", 13, "bold"))
        self.fw_summary_lbl.pack(anchor="w", padx=8, pady=(2, 4))
        self.fw_table_box = ctk.CTkTextbox(self.tab_fw_mon, height=290, font=("Consolas", 11))
        self.fw_table_box.pack(fill="both", expand=True, padx=5, pady=4)

        self.rname_in = ctk.CTkEntry(self.tab_deploy, placeholder_text="Нове ім'я роутера (Identity)", width=260)
        self.rname_in.pack(pady=8)
        self.lan_in = ctk.CTkEntry(self.tab_deploy, placeholder_text="LAN IP (напр. 192.168.10.1/24)", width=260)
        self.lan_in.pack(pady=8)
        self.deploy_btn = ctk.CTkButton(self.tab_deploy, text="Обрати .rsc.j2 шаблон та залити", command=self.run_deploy)
        self.deploy_btn.pack(pady=15)

        fw_row = ctk.CTkFrame(self.tab_net, fg_color="transparent")
        fw_row.pack(fill="x", pady=6)
        self.fw_ip = ctk.CTkEntry(fw_row, placeholder_text="IP для блокування", width=200)
        self.fw_ip.pack(side="left", padx=5)
        self.fw_btn = ctk.CTkButton(fw_row, text="Додати в Blocklist", width=160, command=self.run_fw)
        self.fw_btn.pack(side="left", padx=5)

        vpn_row = ctk.CTkFrame(self.tab_net, fg_color="transparent")
        vpn_row.pack(fill="x", pady=6)
        self.vpn_u = ctk.CTkEntry(vpn_row, placeholder_text="VPN Логін", width=130)
        self.vpn_u.pack(side="left", padx=5)
        self.vpn_p = ctk.CTkEntry(vpn_row, placeholder_text="VPN Пароль", width=130)
        self.vpn_p.pack(side="left", padx=5)
        self.vpn_btn = ctk.CTkButton(vpn_row, text="Створити L2TP VPN", width=160, command=self.run_vpn)
        self.vpn_btn.pack(side="left", padx=5)

        q_row = ctk.CTkFrame(self.tab_net, fg_color="transparent")
        q_row.pack(fill="x", pady=6)
        self.q_ip = ctk.CTkEntry(q_row, placeholder_text="IP клієнта (192.168.88.50)", width=160)
        self.q_ip.pack(side="left", padx=5)
        self.q_lim = ctk.CTkEntry(q_row, placeholder_text="Ліміт Up/Down (20M/50M)", width=150)
        self.q_lim.pack(side="left", padx=5)
        self.q_btn = ctk.CTkButton(q_row, text="Обмежити швидкість", width=160, command=self.run_queue)
        self.q_btn.pack(side="left", padx=5)

        ctk.CTkLabel(self.tab_bkp, text="Створює .backup та .rsc на роутері, завантажує в папку /backups і видаляє з роутера.").pack(pady=15)
        name_row = ctk.CTkFrame(self.tab_bkp, fg_color="transparent")
        name_row.pack(pady=6)
        self.bkp_name = ctk.CTkEntry(name_row, placeholder_text="Назва (для .backup і .rsc)", width=260)
        self.bkp_name.pack(side="left", padx=5)
        self.bkp_stamp = ctk.CTkCheckBox(name_row, text="Додати дату й час")
        self.bkp_stamp.select()
        self.bkp_stamp.pack(side="left", padx=10)
        self.bkp_btn = ctk.CTkButton(self.tab_bkp, text="Зробити повний Backup + Export зараз", height=40, command=self.run_backup)
        self.bkp_btn.pack(pady=10)
        self.styled_buttons = [self.deploy_btn, self.fw_btn, self.vpn_btn, self.q_btn, self.bkp_btn, self.fw_refresh_btn, self.dev_refresh_btn, self.topo_refresh_btn]

    def _build_log_area(self):
        self.log_box = ctk.CTkTextbox(self, height=110, corner_radius=10, font=("Consolas", 12))
        self.log_box.pack(fill="both", expand=True, padx=15, pady=(4, 12))
        self.log("Готово до роботи.")

    def _redraw_charts(self):
        is_light = ctk.get_appearance_mode().lower() == "light"
        pal = palette("light" if is_light else "dark")
        bg = pal["surface"]
        ax_bg = pal["surface"]
        fg = pal["muted"]
        grid_c = pal["grid"]
        self.fig.patch.set_facecolor(bg)
        x = list(range(self.max_points))
        self.ax_cpu.clear()
        self.ax_cpu.set_facecolor(ax_bg)
        self.ax_cpu.plot(x, list(self.cpu_hist), color=ORANGE, linewidth=2.2, label="CPU %")
        self.ax_cpu.fill_between(x, list(self.cpu_hist), color=ORANGE, alpha=0.22)
        self.ax_cpu.set_ylim(0, 100)
        self.ax_cpu.set_ylabel("CPU %", color=fg, fontsize=9)
        self.ax_cpu.set_title("Навантаження процесора (CPU %) та мережевий трафік (Mbps)", color=fg, fontsize=10, fontweight="bold")
        self.ax_cpu.tick_params(colors=fg, labelsize=8, labelbottom=False)
        self.ax_cpu.grid(True, linestyle="-", alpha=0.8, color=grid_c, linewidth=0.7)
        self.ax_cpu.legend(loc="upper left", fontsize=8, facecolor=ax_bg, edgecolor=grid_c, labelcolor=fg)
        self.ax_net.clear()
        self.ax_net.set_facecolor(ax_bg)
        self.ax_net.plot(x, list(self.rx_hist), color=VIOLET, linewidth=2.2, label="RX (Download)")
        self.ax_net.fill_between(x, list(self.rx_hist), color=VIOLET, alpha=0.28)
        self.ax_net.plot(x, list(self.tx_hist), color=CYAN, linewidth=2.2, label="TX (Upload)")
        self.ax_net.fill_between(x, list(self.tx_hist), color=CYAN, alpha=0.18)
        self.ax_net.set_ylim(0, max(max(self.rx_hist), max(self.tx_hist), 1.0) * 1.2)
        self.ax_net.set_ylabel("Mbps", color=fg, fontsize=9)
        self.ax_net.tick_params(colors=fg, labelsize=8, labelbottom=False)
        self.ax_net.grid(True, linestyle="-", alpha=0.8, color=grid_c, linewidth=0.7)
        self.ax_net.legend(loc="upper left", fontsize=8, facecolor=ax_bg, edgecolor=grid_c, labelcolor=fg)
        for ax in (self.ax_cpu, self.ax_net):
            for sp in ax.spines.values():
                sp.set_visible(False)
        self.canvas.draw_idle()

    def _apply_modern_theme(self):
        """Темні «картки» на майже чорному фоні, фіолетові акценти (як у сучасних дашбордах)."""
        self.configure(fg_color=_pair("bg"))
        for frame in (self.top_frame, ):
            frame.configure(fg_color=_pair("surface"))
        self.tabs.configure(
            fg_color=_pair("surface"),
            segmented_button_fg_color=_pair("surface2"),
            segmented_button_unselected_color=_pair("surface2"),
            segmented_button_unselected_hover_color=_pair("border"),
            text_color=_pair("text"),
        )
        for box in (self.dev_table_box, self.log_box, self.topology_view.details, self.topology_view.events):
            box.configure(fg_color=_pair("surface2"), text_color=_pair("text"))
        for card_row in (self.mon_cards, self.dev_cards, self.topology_view.cards):
            card_row.apply_palette(ctk.get_appearance_mode())
            for c in card_row.cards.values():
                c.configure(fg_color=_pair("surface2"))
        self._redraw_charts()

    def change_theme(self, mode):
        ctk.set_appearance_mode(mode.lower())
        self._redraw_charts()
        self.topology_view.redraw()
        for row in (self.mon_cards, self.dev_cards, self.topology_view.cards):
            row.apply_palette(mode)
            for c in row.cards.values():
                c.configure(fg_color=_pair("surface2"))
        self.settings["theme"] = mode
        save_settings(self.settings)

    def change_accent(self, choice):
        fg, hover = ACCENT_COLORS[choice]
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
        self.tabs.configure(segmented_button_selected_color=fg, segmented_button_selected_hover_color=hover)
        for menu in (self.color_menu, self.theme_menu, self.iface_menu, self.fw_table_menu):
            menu.configure(fg_color=fg, button_color=hover, button_hover_color=hover)
        self.dev_only_online.configure(fg_color=fg, hover_color=hover)

    def log(self, text):
        self.after(0, lambda: (self.log_box.insert("end", f"> {text}\n"), self.log_box.see("end")))

    def _run_bg(self, func, *args):
        if not self.is_connected:
            show_warning(self, "Помилка", "Спочатку підключіться до роутера!")
            return
        threading.Thread(target=func, args=args, daemon=True).start()

    def toggle_conn(self):
        if not self.is_connected:
            threading.Thread(target=self._connect_worker, daemon=True).start()
        else:
            self.monitoring_active = False
            self.fw_mon_active = False
            self.topo_live_active = False
            self.topo_live_btn.configure(text="Автооновлення (3с)", fg_color=self.accent_color)
            self.topology_view.reset()
            self.mt.close()
            self.is_connected = False
            self.conn_btn.configure(text="Підключитись", fg_color=self.accent_color)
            self.iface_menu.configure(values=["Спочатку підключіться"])
            self.iface_menu.set("Спочатку підключіться")
            self.info_lbl.configure(text=NO_ROUTER_TEXT)
            self.log("Відключено.")

    def _connect_worker(self):
        try:
            self.mt.connect_all(self.host_in.get(), self.user_in.get(), self.pass_in.get())
            ifaces = self.mt.get_interfaces()
            self.is_connected = True
            self.settings["host"] = self.host_in.get().strip()
            self.settings["username"] = self.user_in.get().strip()
            save_settings(self.settings)
            self.after(0, lambda: self.conn_btn.configure(text="Відключитись", fg_color="#D9534F"))
            if ifaces:
                self.after(0, lambda: (self.iface_menu.configure(values=ifaces), self.iface_menu.set(ifaces[0])))
            self.log(f"Підключено до {self.host_in.get()}. Знайдено інтерфейсів: {len(ifaces)}")
            self._fetch_router_info()
            self._fetch_devices()
            self._fetch_topology()
        except Exception as e:
            self.log(f"Помилка підключення: {e}")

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
            self.after(0, lambda: self._show_devices(counts, rows))
        except Exception as e:
            self.log(f"Помилка списку пристроїв: {e}")

    def _show_monitor_cards(self, d):
        self.mon_cards.set("cpu", float(d["cpu"]))
        self.mon_cards.set("ram", float(d["ram"]))
        self.mon_cards.set("rx", float(d["rx_mbps"]))
        self.mon_cards.set("tx", float(d["tx_mbps"]))

    def _show_devices(self, counts, rows):
        for key, value in zip(("total", "online", "offline"), counts):
            self.dev_cards.set(key, value)
        box = self.dev_table_box
        box.delete("1.0", "end")
        box.insert("end", build_header())
        for tag, text in rows:
            box.insert("end", DOT + " ", tag)
            box.insert("end", text + "\n")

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
            time.sleep(3)

    def _fetch_topology(self):
        try:
            snapshot = self.mt.get_network_snapshot()
        except Exception as e:
            self.log(f"Помилка топології: {e}")
            self.topo_live_active = False
            self.after(0, lambda: self.topo_live_btn.configure(text="Автооновлення (3с)", fg_color=self.accent_color))
            return
        self.after(0, lambda: self.topology_view.show_snapshot(snapshot))

    def block_selected_device(self):
        ip = self.dev_block_ip.get().strip()
        if not ip:
            show_warning(self, "Увага", "Введіть IP-адресу пристрою!")
            return
        self._run_bg(lambda: (self.mt.add_firewall_block(ip, comment="Blocked from Devices tab"), self.log(f"Пристрій {ip} додано у PY_BLOCKLIST."), self.after(0, lambda: self.dev_block_ip.delete(0, "end"))))

    def toggle_monitoring(self):
        if not self.is_connected:
            show_warning(self, "Помилка", "Спочатку підключіться до роутера!")
            return
        self.monitoring_active = not self.monitoring_active
        if self.monitoring_active:
            self.mon_btn.configure(text="Зупинити графіки", fg_color="#D9534F")
            threading.Thread(target=self._monitor_loop, daemon=True).start()
        else:
            self.mon_btn.configure(text="Запустити графіки (2с)", fg_color=self.accent_color)

    def _monitor_loop(self):
        while self.monitoring_active and self.is_connected:
            try:
                d = self.mt.get_monitoring_data(self.iface_menu.get())
                self.cpu_hist.append(int(d['cpu']))
                self.rx_hist.append(float(d['rx_mbps']))
                self.tx_hist.append(float(d['tx_mbps']))
                self.after(0, lambda d=d: (self._show_monitor_cards(d), self._redraw_charts()))
            except Exception as e:
                self.log(f"Помилка моніторингу: {e}")
                self.monitoring_active = False
                self.after(0, lambda: self.mon_btn.configure(text="Запустити графіки (2с)", fg_color=self.accent_color))
                break
            time.sleep(2)

    def refresh_fw_once(self):
        self._run_bg(self._fetch_fw_stats)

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
            self._fetch_fw_stats()
            time.sleep(2)

    def _fetch_fw_stats(self):
        table = self.fw_table_menu.get()
        try:
            data = self.mt.get_firewall_stats(table)
            summary = f"Активних з'єднань: {data['total_connections']}  |  У списку PY_BLOCKLIST: {data['blocked_ips_count']}  |  Таблиця: {table.upper()}"
            lines = [f"{'#':<3} | {'ST':<3} | {'CHAIN':<10} | {'ACTION':<22} | {'PROTO/PORT':<13} | {'PACKETS':<10} | {'TRAFFIC (MB)':<12} | COMMENT\n", "-" * 115 + "\n"]
            for r in data["rules"]:
                status = "OFF" if r["disabled"] else "ON"
                proto_port = f"{r['protocol']}:{r['dst_port']}" if r['dst_port'] else str(r['protocol'])
                lines.append(f"{r['num']:<3} | {status:<3} | {r['chain']:<10} | {r['action']:<22} | {proto_port:<13} | {r['packets']:<10} | {r['mb']:<12} | {r['comment']}\n")
            self.after(0, lambda: (self.fw_summary_lbl.configure(text=summary), self.fw_table_box.delete("1.0", "end"), self.fw_table_box.insert("end", "".join(lines))))
        except Exception as e:
            self.log(f"Помилка моніторингу Firewall: {e}")
            self.fw_mon_active = False
            self.after(0, lambda: self.fw_live_btn.configure(text="Автооновлення (2с)", fg_color=self.accent_color))

    def run_fw_reset(self):
        table = self.fw_table_menu.get()
        self._run_bg(lambda: (self.mt.reset_firewall_counters(table), self.log(f"Лічильники {table.upper()} скинуто."), self._fetch_fw_stats()))


    def run_deploy(self):
        path = filedialog.askopenfilename(filetypes=[("Jinja2 / RSC Templates", "*.j2 *.rsc")])
        if path:
            self._run_bg(self._worker_deploy, path, {"router_name": self.rname_in.get(), "lan_ip": self.lan_in.get()})

    def _worker_deploy(self, path, ctx):
        try:
            self.log("Завантаження шаблону...")
            out = self.mt.deploy_template(path, ctx)
            self.log(f"Застосовано! Відповідь: {out.strip() or 'OK'}")
        except Exception as e:
            self.log(f"Помилка заливки: {e}")

    def run_fw(self):
        try:
            ip = validate_ip(self.fw_ip.get())
        except ValueError as e:
            show_warning(self, "Увага", str(e))
            return
        self._run_bg(lambda: (self.mt.add_firewall_block(ip), self.log(f"IP {ip} заблоковано.")))

    def run_vpn(self):
        user, pwd = self.vpn_u.get().strip(), self.vpn_p.get()
        self._run_bg(lambda: (self.mt.create_vpn_user(user, pwd), self.log(f"VPN користувач {user} створений.")))

    def run_queue(self):
        ip, lim = self.q_ip.get().strip(), self.q_lim.get().strip()
        self._run_bg(lambda: (self.mt.set_simple_queue(f"Limit{ip}", ip, lim), self.log(f"Чергу {lim} для {ip} створено.")))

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
    if check_login():
        app = FullMikroTikApp()
        app.mainloop()
