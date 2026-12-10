"""Модель мережі: список пристроїв, їх збагачення, топологія та події.

Усі функції «чисті» (без мережі й вікон), тому добре тестуються.
"""
import re

from device_recognition import classify_device
from oui import normalize_mac

NO_NAME = "(без імені)"


# ---------------------------------------------------------------- список пристроїв

def build_device_list(leases, arp_entries):
    """DHCP-оренди + ARP -> список пристроїв (раніше це робилося всередині get_connected_devices)."""
    arp_map = {}
    for a in arp_entries:
        ip = a.get("address")
        if ip:
            arp_map[ip] = {
                "mac": a.get("mac-address", "-"),
                "interface": a.get("interface", "-"),
                "complete": a.get("complete", False),
                "disabled": a.get("disabled", False),
            }

    devices = []
    seen_ips = set()

    for lease in leases:
        ip = lease.get("active-address") or lease.get("address")
        if not ip:
            continue
        seen_ips.add(ip)
        arp_info = arp_map.get(ip, {})
        status = lease.get("status", "waiting")
        online = status == "bound" or arp_info.get("complete")
        devices.append({
            "ip": ip,
            "mac": lease.get("active-mac-address") or lease.get("mac-address", "-"),
            "hostname": lease.get("host-name") or lease.get("comment") or NO_NAME,
            "interface": arp_info.get("interface", lease.get("server", "-")),
            "state": "ONLINE" if online else "OFFLINE",
            "expires": lease.get("expires-after", "static" if lease.get("dynamic") is False else "-"),
        })

    for ip, arp_info in arp_map.items():
        if ip not in seen_ips and not arp_info.get("disabled"):
            devices.append({
                "ip": ip,
                "mac": arp_info.get("mac", "-"),
                "hostname": "(Static IP / ARP)",
                "interface": arp_info.get("interface", "-"),
                "state": "ONLINE" if arp_info.get("complete") else "ARP",
                "expires": "static",
            })

    devices.sort(key=lambda d: [int(x) for x in d["ip"].split(".") if x.isdigit()])
    return devices


# ---------------------------------------------------------------- збагачення

def device_key(device):
    """Стабільний ідентифікатор пристрою: MAC (якщо є), інакше IP."""
    return normalize_mac(device.get("mac")) or device.get("ip") or "?"


def _signal_text(value):
    if value is None or str(value).strip() == "":
        return "-"
    value = str(value).strip()
    return f"{value} dBm" if re.fullmatch(r"-?\d+", value) else value


def _plain(value):
    return "-" if value is None or str(value).strip() == "" else str(value).strip()


def enrich_devices(devices, bridge_hosts=None, wifi_clients=None, oui_table=None):
    """Додає до кожного пристрою порт підключення, Wi-Fi дані та розпізнаний тип/виробника.

    bridge_hosts — /interface/bridge/host (на якому порту видно MAC);
    wifi_clients — registration-table Wi-Fi (сигнал, швидкість).
    """
    port_by_mac = {}
    for host in bridge_hosts or []:
        if str(host.get("local", "")).lower() == "true" or host.get("local") is True:
            continue
        mac = normalize_mac(host.get("mac-address"))
        port = host.get("on-interface")
        if mac and port:
            port_by_mac[mac] = port

    wifi_by_mac = {}
    for client in wifi_clients or []:
        mac = normalize_mac(client.get("mac-address"))
        if mac:
            wifi_by_mac[mac] = client

    result = []
    for d in devices:
        item = dict(d)
        mac = normalize_mac(d.get("mac"))
        wifi = wifi_by_mac.get(mac)
        port = (wifi or {}).get("interface") or port_by_mac.get(mac) or d.get("interface") or "-"
        item["port"] = port
        item["signal"] = _signal_text((wifi or {}).get("signal") or (wifi or {}).get("signal-strength")) if wifi else "-"
        item["tx_rate"] = _plain((wifi or {}).get("tx-rate")) if wifi else "-"
        item["rx_rate"] = _plain((wifi or {}).get("rx-rate")) if wifi else "-"
        item["wifi_uptime"] = _plain((wifi or {}).get("uptime")) if wifi else "-"
        if wifi:
            item["state"] = "ONLINE"   # якщо клієнт є в таблиці Wi-Fi, він точно підключений
        item.update(classify_device(d.get("hostname"), d.get("mac"), oui_table=oui_table))
        item["key"] = device_key(item)
        result.append(item)
    return result


def device_title(device):
    """Короткий підпис: «iPhone-Olga (192.168.50.10)», «Apple (192.168.50.10)» або лише IP."""
    host = device.get("hostname") or ""
    ip = device.get("ip") or "?"
    if host and host != NO_NAME and not host.startswith("("):
        return f"{host} ({ip})"
    vendor = device.get("vendor") or ""
    if vendor and vendor not in ("-", "Приватний MAC"):
        return f"{vendor} ({ip})"
    return ip


# ---------------------------------------------------------------- топологія

def port_kind(name):
    """'wifi', 'ethernet' або 'other' за назвою інтерфейсу."""
    n = (name or "").lower()
    if n.startswith(("wlan", "wifi", "wifiwave")):
        return "wifi"
    if n.startswith(("ether", "sfp", "qsfp", "combo")):
        return "ethernet"
    return "other"


def build_topology(router_name, devices):
    """Групує пристрої за портами: роутер -> порти -> пристрої."""
    groups = {}
    for d in devices:
        groups.setdefault(d.get("port") or "-", []).append(d)
    ports = []
    for name in sorted(groups):
        members = groups[name]
        ports.append({
            "name": name,
            "kind": port_kind(name),
            "devices": members,
            "online": sum(1 for m in members if m.get("state") == "ONLINE"),
        })
    return {"router": router_name or "Роутер", "ports": ports}


# ---------------------------------------------------------------- події

def diff_devices(old, new):
    """Порівнює два знімки мережі й повертає список подій (kind, key, text).

    old=None означає «перше завантаження»: подій немає, щоб не засипати журнал.
    """
    if old is None:
        return []
    old_map = {d["key"]: d for d in old}
    new_map = {d["key"]: d for d in new}
    events = []
    for key, d in new_map.items():
        title = device_title(d)
        before = old_map.get(key)
        if before is None:
            if d.get("state") == "ONLINE":
                events.append(("joined", key, f"Новий пристрій у мережі: {title}"))
            else:
                events.append(("new", key, f"Новий запис (офлайн): {title}"))
            continue
        if before.get("state") != "ONLINE" and d.get("state") == "ONLINE":
            events.append(("online", key, f"Підключився: {title}"))
        elif before.get("state") == "ONLINE" and d.get("state") != "ONLINE":
            events.append(("left", key, f"Вийшов з мережі: {title}"))
        if before.get("ip") != d.get("ip"):
            events.append(("ip", key, f"Змінив IP: {before.get('ip')} → {d.get('ip')} ({title})"))
        if before.get("port") != d.get("port") and "-" not in (before.get("port"), d.get("port")):
            events.append(("moved", key, f"Змінив порт: {before.get('port')} → {d.get('port')} ({title})"))
    for key, d in old_map.items():
        if key not in new_map:
            events.append(("removed", key, f"Зник зі списку: {device_title(d)}"))
    return events


# ---------------------------------------------------------------- тексти для вікна

def device_label(device, max_len=14):
    """Підпис під вузлом: ім'я, інакше виробник, інакше IP (обрізаний)."""
    host = device.get("hostname") or ""
    vendor = device.get("vendor") or ""
    if host and host != NO_NAME and not host.startswith("("):
        text = host
    elif vendor and vendor not in ("-", "Приватний MAC"):
        text = vendor
    else:
        text = device.get("ip") or "?"
    return text if len(text) <= max_len else text[:max_len - 1] + "…"


def format_topology_summary(devices):
    online = sum(1 for d in devices if d.get("state") == "ONLINE")
    return f"Пристроїв: {len(devices)}  |  Онлайн: {online}  |  Офлайн: {len(devices) - online}"


CONFIDENCE_TEXT = {"high": "висока", "medium": "середня", "low": "низька"}
PORT_KIND_TEXT = {"wifi": "Wi-Fi", "ethernet": "кабель", "other": "інше"}


def format_device_details(device):
    """Багаторядковий опис вибраного пристрою для правої панелі."""
    state = "ONLINE" if device.get("state") == "ONLINE" else "OFFLINE"
    title = device.get("hostname") if device_label(device, 99) == device.get("hostname") else device_title(device)
    lines = [
        str(title),
        f"Статус: {state}",
        "",
        f"Тип: {device.get('label', '-')}",
        f"Точність визначення: {CONFIDENCE_TEXT.get(device.get('confidence'), '-')} ({device.get('reason', '-')})",
        f"Виробник: {device.get('vendor', '-')}",
        f"IP: {device.get('ip', '-')}",
        f"MAC: {device.get('mac', '-')}",
        f"Порт: {device.get('port', '-')} ({PORT_KIND_TEXT.get(port_kind(device.get('port')), '-')})",
    ]
    if port_kind(device.get("port")) == "wifi" or device.get("signal", "-") != "-":
        lines += [
            f"Сигнал: {device.get('signal', '-')}",
            f"Швидкість TX / RX: {device.get('tx_rate', '-')} / {device.get('rx_rate', '-')}",
            f"У Wi-Fi вже: {device.get('wifi_uptime', '-')}",
        ]
    lines.append(f"Оренда DHCP: {device.get('expires', '-')}")
    if device.get("private_mac"):
        lines += ["", "MAC приватний: пристрій приховує справжню адресу,", "тому виробника визначити неможливо."]
    return "\n".join(lines)


EVENT_TAGS = {"joined": "good", "online": "good", "left": "bad", "removed": "bad"}


def event_tag(kind):
    """Колір запису в журналі подій: good (зелений), bad (червоний), warn (помаранчевий)."""
    return EVENT_TAGS.get(kind, "warn")
