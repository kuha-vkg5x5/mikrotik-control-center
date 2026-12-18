import os
import time
import threading
import ipaddress
import re
from librouteros import connect
from router_info import parse_router_info
from netmodel import build_device_list, enrich_devices
from tunnels import build_tunnel_rows
from app_paths import data_path
from internet_status import PING_TARGETS, describe_replies, evaluate, public_traffic, summarize_ping
from router_logs import normalize as normalize_logs
from ping_tool import parse_ping_result, normalize_host
import client_actions as ca
from connect_options import make_ssl_context
import wan_status

def validate_ip(value: str) -> str:
    """Перевіряє IP-адресу. Повертає чисту адресу або кидає ValueError."""
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        raise ValueError(f"Некоректна IP-адреса: {value!r}")


BACKUP_NAME_RE = re.compile(r"[A-Za-z0-9_-]{1,50}")


def build_backup_name(host, custom_name="", add_timestamp=True, now=None):
    """Формує базову назву бекапу (без розширення).

    Порожня назва дає стандартну mt_<host>_<дата>. Власна назва може містити лише
    латинські літери, цифри, '_' та '-' (до 50 символів): вона потрапляє в команду для роутера.
    """
    custom_name = (custom_name or "").strip()
    stamp = time.strftime("%Y%m%d_%H%M%S", now or time.localtime())
    if not custom_name:
        return f"mt_{host}_{stamp}"
    if not BACKUP_NAME_RE.fullmatch(custom_name):
        raise ValueError("Назва бекапу: лише латинські літери, цифри, _ та - (до 50 символів).")
    return f"{custom_name}_{stamp}" if add_timestamp else custom_name


def reboot_router(host, username, password, api_port=8728, connect_fn=connect):
    """Перезавантажує інший MikroTik (окреме підключення, головне не чіпає). Не кидає виняток: {'ok','message','method'}.

    Після команди роутер сам рве зв'язок — це ознака успіху, а не помилка."""
    host = str(host or "").strip()
    try:
        host = validate_ip(host)
        str(username).encode("ascii")
        str(password).encode("ascii")
    except Exception as e:
        return ca.result(False, f"Некоректні дані підключення: {e}", "error")
    try:
        api = connect_fn(username=str(username).strip(), password=password, host=host, port=int(api_port), timeout=10)
    except Exception as e:
        return ca.result(False, f"Не вдалося підключитися до {host}: {e}\nПеревірте логін, пароль і що на ньому ввімкнено API (порт {api_port}).", "error")
    try:
        list(api("/system/reboot"))
    except (OSError, EOFError, ConnectionError):
        pass                                                   # зв'язок обірвано через перезавантаження
    except Exception as e:
        if type(e).__name__ in ("ConnectionClosed", "FatalError"):
            pass
        else:
            return ca.result(False, f"Роутер {host} відмовив у перезавантаженні: {e}", "error")
    finally:
        try:
            api.close()
        except Exception:
            pass
    return ca.result(True, f"Команду перезавантаження надіслано на {host}. Він буде недоступний близько хвилини.", "reboot")


class MikroTikManager:
    def __init__(self):
        self.api = None
        self.lock = threading.Lock()
        self.host = None
        self.username = None
        self.password = None
        self.api_port = 8728
        self.ssh_port = 22

    def connect_all(self, host, username, password, api_port=8729, ssh_port=22, use_ssl=False):
        try:
            username.encode('ascii')
            password.encode('ascii')
        except UnicodeEncodeError:
            raise ValueError("Логін та пароль мають містити лише латинські літери!")

        self.host = host.strip()
        self.username = username.strip()
        self.password = password
        self.api_port = int(api_port)
        self.ssh_port = int(ssh_port)

        with self.lock:
            options = {"ssl_wrapper": make_ssl_context().wrap_socket} if use_ssl else {}
            self.api = connect(
                username=self.username,
                password=self.password,
                host=self.host,
                port=self.api_port,
                timeout=10,
                **options
            )

    def close(self):
        with self.lock:
            if self.api:
                try:
                    self.api.close()
                except Exception:
                    pass
                self.api = None

    def get_interfaces(self):
        with self.lock:
            return [i.get('name') for i in list(self.api.path('interface')) if i.get('name')]

    def get_router_info(self):
        """Повертає словник з інформацією про роутер (ім'я, модель, версія, uptime, RAM...)."""
        with self.lock:
            resource = next(iter(self.api.path('system', 'resource')), {})
            identity = next(iter(self.api.path('system', 'identity')), {})
            try:
                routerboard = next(iter(self.api.path('system', 'routerboard')), {})
            except Exception:
                routerboard = {}  # на віртуальних роутерах (CHR) цієї таблиці немає
        return parse_router_info(resource, identity, routerboard)

    def get_monitoring_data(self, interface_name):
        with self.lock:
            res = list(self.api.path('system', 'resource'))[0]
            identity = list(self.api.path('system', 'identity'))[0]
            traffic = list(self.api('/interface/monitor-traffic', interface=interface_name, once=True))[0]

        rx_mbps = round(int(traffic.get('rx-bits-per-second', 0)) / 1_000_000, 2)
        tx_mbps = round(int(traffic.get('tx-bits-per-second', 0)) / 1_000_000, 2)
        from mem_format import usage
        ram = usage(res.get('total-memory'), res.get('free-memory'))
        disk = usage(res.get('total-hdd-space'), res.get('free-hdd-space'))
        return {
            "name": identity.get("name"),
            "cpu": res.get("cpu-load"),
            "ram": ram["pct"],
            "ram_info": ram,
            "disk": disk["pct"],
            "disk_info": disk,
            "rx_mbps": rx_mbps,
            "tx_mbps": tx_mbps
        }

    def get_connected_devices(self):
        """Список пристроїв із DHCP-оренд і ARP (логіка в netmodel.build_device_list)."""
        with self.lock:
            leases = list(self.api.path('ip', 'dhcp-server', 'lease'))
            arp_entries = list(self.api.path('ip', 'arp'))
        return build_device_list(leases, arp_entries)

    def _try_list(self, *parts):
        """Читає таблицю роутера; якщо її немає у цій версії RouterOS, повертає []. Викликати під self.lock."""
        try:
            return list(self.api.path(*parts))
        except Exception:
            return []

    def get_network_snapshot(self):
        """Знімок мережі для топології: назва роутера + пристрої з портами, Wi-Fi даними та розпізнаним типом."""
        with self.lock:
            leases = list(self.api.path('ip', 'dhcp-server', 'lease'))
            arp_entries = list(self.api.path('ip', 'arp'))
            identity = next(iter(self._try_list('system', 'identity')), {})
            bridge_hosts = self._try_list('interface', 'bridge', 'host')
            wifi_clients = []
            # назва таблиці Wi-Fi залежить від версії RouterOS
            for table in (('interface', 'wifi'), ('interface', 'wifiwave2'), ('interface', 'wireless')):
                wifi_clients = self._try_list(*table, 'registration-table')
                if wifi_clients:
                    break
        devices = enrich_devices(build_device_list(leases, arp_entries), bridge_hosts, wifi_clients)
        return {"router_name": identity.get("name") or "Роутер", "devices": devices}

    def get_tunnels_snapshot(self):
        """Знімок VPN-тунелів: WireGuard-піри, L2TP (активні сесії й клієнтські інтерфейси), EoIP.

        Якщо якоїсь таблиці немає у цій версії RouterOS (наприклад, WireGuard на RouterOS 6), вона просто порожня.
        """
        with self.lock:
            wg_peers = self._try_list('interface', 'wireguard', 'peers')
            ppp_active = self._try_list('ppp', 'active')
            l2tp_clients = self._try_list('interface', 'l2tp-client')
            eoip = self._try_list('interface', 'eoip')
        return build_tunnel_rows(wg_peers, ppp_active, l2tp_clients, eoip)

    def get_blocking_snapshot(self):
        """Таблиці для розділу «Блокування»: DNS, NAT/filter/raw, address-list і журнал. Відсутня таблиця = []."""
        with self.lock:
            return {
                "dns": next(iter(self._try_list('ip', 'dns')), {}),
                "dns_static": self._try_list('ip', 'dns', 'static'),
                "nat": self._try_list('ip', 'firewall', 'nat'),
                "filter": self._try_list('ip', 'firewall', 'filter'),
                "raw": self._try_list('ip', 'firewall', 'raw'),
                "address_list": self._try_list('ip', 'firewall', 'address-list'),
                "log": self._try_list('log'),
                "logging_cfg": self._try_list('system', 'logging'),
            }

    def get_firewall_stats(self, table="filter"):
        with self.lock:
            rules = list(self.api.path('ip', 'firewall', table))
            conn_res = list(self.api('/ip/firewall/connection/print', **{'count-only': True}))
            total_conns = conn_res[0].get('ret', '?') if conn_res else '?'
            addr_list = list(self.api.path('ip', 'firewall', 'address-list'))

        parsed_rules = []
        for idx, r in enumerate(rules):
            mb_val = round(int(r.get('bytes', 0)) / (1024 * 1024), 2)
            parsed_rules.append({
                "num": idx,
                "chain": r.get('chain', '-'),
                "action": r.get('action', '-'),
                "protocol": r.get('protocol', 'any'),
                "dst_port": r.get('dst-port', ''),
                "packets": int(r.get('packets', 0)),
                "mb": mb_val,
                "disabled": r.get('disabled', False),
                "comment": r.get('comment', '')
            })
        return {
            "total_connections": total_conns,
            "blocked_ips_count": len([a for a in addr_list if a.get('list') == 'PY_BLOCKLIST']),
            "rules": parsed_rules
        }

    def get_firewall_analytics(self):
        """Сирі дані для аналітики блокувань: правила filter і raw, address-list та назва роутера."""
        with self.lock:
            filter_rules = self._try_list('ip', 'firewall', 'filter')
            raw_rules = self._try_list('ip', 'firewall', 'raw')
            address_list = self._try_list('ip', 'firewall', 'address-list')
            identity = next(iter(self._try_list('system', 'identity')), {})
        return {"router_name": identity.get("name") or "router", "rules": filter_rules + raw_rules,
                "address_list": address_list}

    def get_internet_status(self, targets=PING_TARGETS):
        """Чи є інтернет: ping до публічних адрес із роутера + маршрут за замовчуванням.

        Другу адресу пінгуємо, лише якщо перша не відповіла (щоб не затримувати роутер).
        Повертає словник evaluate() + 'router_name'.
        """
        pings, details = {}, []
        for target in targets:
            try:
                with self.lock:
                    replies = list(self.api('/ping', address=target, count=2))
                details.append(f"ping {target}: {describe_replies(replies)}")
            except Exception as e:
                replies = []
                details.append(f"ping {target}: помилка роутера — {e}")
            pings[target] = summarize_ping(replies)
            if pings[target]["received"] > 0:
                break
        with self.lock:
            routes, route_note = self._read_default_routes()
            identity = next(iter(self._try_list('system', 'identity')), {})
            running = {str(i.get('name')): str(i.get('running')).lower() in ('true', 'yes') for i in self._try_list('interface')}
        details.append(route_note)
        wan = wan_status.summarize(routes, running)
        details.extend(wan_status.detail_lines(wan))
        traffic = None
        if not any(p["received"] > 0 for p in pings.values()):      # ICMP мовчить: дивимось на трафік клієнтів
            with self.lock:
                try:
                    conns = list(self.api.path('ip', 'firewall', 'connection'))
                except Exception as e:
                    conns = []
                    details.append(f"таблиця з'єднань: не вдалося прочитати ({e})")
            traffic = public_traffic(conns)
            details.append(f"з'єднань із зовнішніми адресами, що відповідають: {traffic['count']}"
                           + (f" (приклад {traffic['example']})" if traffic["example"] else ""))
        status = evaluate(pings, routes, traffic)
        status["router_name"] = identity.get("name") or "router"
        status["wan"] = wan
        status["details"] = details
        return status

    def ping_host(self, address, count=4):
        """Пінг клієнта з роутера (так працює й для пристроїв за NAT та всередині VPN). Не кидає виняток:
        помилка роутера повертається як результат зі status='error'."""
        host = normalize_host(address)
        if not host:
            return parse_ping_result(None, error=f"некоректна адреса: {address}")
        try:
            with self.lock:
                replies = list(self.api('/ping', address=host, count=int(count)))
        except Exception as e:
            return parse_ping_result(None, error=e)
        return parse_ping_result(replies)

    def reconnect_client(self, ip, mac):
        """Змушує клієнта підключитися до мережі заново. Не кидає виняток: результат {'ok','message','method'}.

        Wi-Fi: клієнта вилучають із таблиці підключених. Інакше (дріт): видаляється його ДИНАМІЧНА DHCP-оренда
        й скидаються його з'єднання. Статичні оренди й правила роутера не чіпаються."""
        ip = str(ip or "").strip()
        try:
            with self.lock:
                for table in ca.WIFI_TABLES:
                    reg = (*table, 'registration-table')
                    ids = ca.wifi_ids(self._try_list(*reg), mac)
                    if ids:
                        self.api.path(*reg).remove(*ids)
                        return ca.wifi_result(len(ids))
                leases = ca.lease_ids(self._try_list('ip', 'dhcp-server', 'lease'), mac, ip)
                if leases:
                    self.api.path('ip', 'dhcp-server', 'lease').remove(*leases)
                conns = ca.connection_ids(self._try_list('ip', 'firewall', 'connection'), ip)
                for part in ca.chunks(conns):
                    self.api.path('ip', 'firewall', 'connection').remove(*part)
            return ca.wired_result(len(leases), len(conns))
        except Exception as e:
            return ca.result(False, f"Помилка роутера: {e}", "error")

    def wake_client(self, mac, interface=None):
        """Wake-on-LAN: роутер надсилає магічний пакет на MAC. Не кидає виняток."""
        formatted = ca.format_mac(mac)
        if not formatted:
            return ca.result(False, f"Некоректний MAC-адрес: {mac}", "error")
        try:
            with self.lock:
                iface = ca.wol_interface(interface, self._try_list('interface', 'bridge'))
                if not iface:
                    return ca.result(False, "Не вдалося визначити інтерфейс для Wake-on-LAN.", "error")
                list(self.api('/tool/wol', mac=formatted, interface=iface))
            return ca.wol_result(formatted, iface)
        except Exception as e:
            return ca.result(False, f"Помилка роутера: {e}", "error")

    def get_interface_counters(self, name):
        """Байтові лічильники інтерфейсу {'rx', 'tx', 'router_name'} або None, якщо такого інтерфейсу немає."""
        with self.lock:
            rows = None
            try:
                rows = list(self.api.rawCmd('/interface/print', f'?name={name}'))
            except Exception:
                rows = [r for r in self._try_list('interface') if r.get('name') == name]
            identity = next(iter(self._try_list('system', 'identity')), {})
        for r in rows:
            if r.get('name') == name:
                try:
                    return {"rx": int(r.get('rx-byte', 0)), "tx": int(r.get('tx-byte', 0)),
                            "router_name": identity.get("name") or "router"}
                except (TypeError, ValueError):
                    return None
        return None

    def _read_default_routes(self):
        """Маршрути за замовчуванням: спершу запит із фільтром на роутері, інакше повна таблиця.
        Повертає (список, текст для діагностики). Викликати під self.lock."""
        errors = []
        routes = None
        for how in ("filter", "full"):
            try:
                if how == "filter":
                    routes = list(self.api.rawCmd('/ip/route/print', '?dst-address=0.0.0.0/0'))
                else:
                    routes = [r for r in self.api.path('ip', 'route') if r.get('dst-address') == '0.0.0.0/0']
                break
            except Exception as e:
                errors.append(f"{how}: {e}")
        if routes is None:
            return [], "маршрути: не вдалося прочитати (" + "; ".join(errors) + ")"
        sample = "; ".join(f"gw={r.get('gateway')} active={r.get('active')} disabled={r.get('disabled')}" for r in routes[:3])
        return routes, f"маршрутів 0.0.0.0/0: {len(routes)}" + (f" ({sample})" if sample else "")

    def get_router_logs(self, limit=500):
        """Останні записи журналу роутера (/log), старі першими."""
        with self.lock:
            entries = self._try_list('log')
        return normalize_logs(entries[-limit:] if limit else entries)

    def reset_firewall_counters(self, table="filter"):
        with self.lock:
            list(self.api(f'/ip/firewall/{table}/reset-counters-all'))

    FW_TABLES = ("filter", "nat", "mangle", "raw")

    def reset_all_firewall_counters(self):
        """Скидає лічильники всіх таблиць Firewall. Повертає (скинуті, {таблиця: помилка})."""
        done, failed = [], {}
        for table in self.FW_TABLES:
            try:
                self.reset_firewall_counters(table)
                done.append(table)
            except Exception as e:
                failed[table] = str(e)
        return done, failed

    def deploy_template(self, template_path, context_vars):
        with open(template_path, "r", encoding="utf-8") as f:
            from jinja2 import Template                       # ліниво: швидший старт програми
            rendered = Template(f.read()).render(**context_vars)
        temp_rsc = data_path("temp_deploy.rsc")
        with open(temp_rsc, "w", encoding="utf-8") as f:
            f.write(rendered)
        ssh = self._get_ssh_client()
        try:
            sftp = ssh.open_sftp()
            sftp.put(temp_rsc, "auto_deploy.rsc")
            sftp.close()
            _, stdout, _ = ssh.exec_command("/import file-name=auto_deploy.rsc")
            out = stdout.read().decode("utf-8", errors="ignore")
            ssh.exec_command("/file remove auto_deploy.rsc")
            return out
        finally:
            ssh.close()
            if os.path.exists(temp_rsc):
                os.remove(temp_rsc)

    def add_firewall_block(self, ip_address, comment="Blocked via Python"):
        ip_address = validate_ip(ip_address)
        with self.lock:
            self.api.path('ip', 'firewall', 'address-list').add(list="PY_BLOCKLIST", address=ip_address, comment=comment)

    def create_vpn_user(self, vpn_user, vpn_pass, service="l2tp", profile="default-encryption"):
        with self.lock:
            self.api.path('ppp', 'secret').add(name=vpn_user, password=vpn_pass, service=service, profile=profile)

    def set_simple_queue(self, name, target_ip, max_limit="50M/50M"):
        with self.lock:
            self.api.path('queue', 'simple').add(name=name, target=target_ip, **{"max-limit": max_limit})

    def create_and_download_backup(self, save_dir=None, name=None, add_timestamp=True):
        save_dir = save_dir or data_path("backups")
        base_name = build_backup_name(self.host, name, add_timestamp)
        os.makedirs(save_dir, exist_ok=True)
        for ext in (".backup", ".rsc"):
            if os.path.exists(os.path.join(save_dir, base_name + ext)):
                raise FileExistsError(f"Файл {base_name}{ext} уже є в папці {save_dir}. Оберіть іншу назву.")
        ssh = self._get_ssh_client()
        try:
            ssh.exec_command(f"/system backup save name={base_name}")
            ssh.exec_command(f"/export file={base_name}")
            time.sleep(2)
            sftp = ssh.open_sftp()
            for ext in [".backup", ".rsc"]:
                sftp.get(f"{base_name}{ext}", os.path.join(save_dir, f"{base_name}{ext}"))
                ssh.exec_command(f"/file remove {base_name}{ext}")
            sftp.close()
            return os.path.abspath(save_dir), base_name
        finally:
            ssh.close()

    def _get_ssh_client(self):
        import paramiko                                       # ліниво: швидший старт програми
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        ssh.connect(hostname=self.host, port=self.ssh_port, username=self.username, password=self.password, timeout=5)
        return ssh
