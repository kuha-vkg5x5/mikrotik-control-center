"""Дії над клієнтом мережі: перепідключення й розбудження (Wake-on-LAN). Чиста логіка без вікон і мережі.

Роутер не вміє перезавантажувати Windows чи телефон. Він може:
  * Wi-Fi: вилучити клієнта з таблиці підключених — той одразу підключається знову;
  * дротовий клієнт: видалити його динамічну DHCP-оренду й скинути його з'єднання в connection tracking;
  * розбудити вимкнений ПК «магічним пакетом» (Wake-on-LAN).
Функції нижче лише вибирають, які записи роутера чіпати, і складають текст відповіді користувачу.
"""
from oui import normalize_mac

WIFI_TABLES = (("interface", "wifi"), ("interface", "wifiwave2"), ("interface", "wireless"))
MAX_CONNECTIONS = 2000       # не більше стільки з'єднань скидаємо за раз
CHUNK = 100                  # скільки id передаємо роутеру в одній команді remove


def _true(value):
    return value is True or str(value).strip().lower() in ("true", "yes")


def host_of(address):
    """'192.168.50.10:443' -> '192.168.50.10'; адреса без порту лишається як є."""
    text = str(address or "").strip()
    return text.rsplit(":", 1)[0] if text.count(":") == 1 else text


def wifi_ids(rows, mac):
    """.id записів таблиці Wi-Fi, що належать цьому MAC."""
    wanted = normalize_mac(mac)
    if not wanted:
        return []
    return [r[".id"] for r in rows if r.get(".id") and normalize_mac(r.get("mac-address")) == wanted]


def lease_ids(leases, mac, ip):
    """.id ДИНАМІЧНИХ DHCP-оренд клієнта. Статичні (задані вручну) ніколи не вибираються."""
    wanted = normalize_mac(mac)
    found = []
    for r in leases:
        if not r.get(".id") or not _true(r.get("dynamic")):
            continue
        same_mac = wanted and wanted in (normalize_mac(r.get("active-mac-address")), normalize_mac(r.get("mac-address")))
        same_ip = ip and ip in (r.get("active-address"), r.get("address"))
        if same_mac or same_ip:
            found.append(r[".id"])
    return found


def connection_ids(connections, ip):
    """.id з'єднань, у яких бере участь адреса клієнта (до MAX_CONNECTIONS штук)."""
    if not ip:
        return []
    keys = ("src-address", "dst-address", "reply-src-address", "reply-dst-address")
    found = [c[".id"] for c in connections if c.get(".id") and any(host_of(c.get(k)) == ip for k in keys)]
    return found[:MAX_CONNECTIONS]


def chunks(items, size=CHUNK):
    return [items[i:i + size] for i in range(0, len(items), size)]


def wol_interface(device_interface, bridges):
    """Інтерфейс, яким слати магічний пакет: той, де бачили пристрій, або перший міст роутера."""
    iface = str(device_interface or "").strip()
    if iface and iface != "-":
        return iface
    for b in bridges or []:
        if b.get("name"):
            return b["name"]
    return None


def format_mac(mac):
    """'aabbccddeeff' / 'AA-BB-...' -> 'AA:BB:CC:DD:EE:FF'; None, якщо це не MAC."""
    digits = normalize_mac(mac)
    return ":".join(digits[i:i + 2] for i in range(0, 12, 2)) if digits else None


def result(ok, message, method=""):
    return {"ok": bool(ok), "message": message, "method": method}


def wifi_result(count):
    return result(True, f"Клієнта відключено від Wi-Fi (записів: {count}). Він підключиться знову сам, зазвичай за кілька секунд.", "wifi")


def wired_result(leases, connections):
    if not leases and not connections:
        return result(False, "Нічого скидати: роутер не знайшов ні динамічної оренди, ні активних з'єднань цього клієнта.", "wired")
    parts = []
    if leases:
        parts.append(f"видалено DHCP-оренду: {leases}")
    if connections:
        parts.append(f"скинуто з'єднань: {connections}")
    return result(True, "Готово: " + ", ".join(parts) + ". Клієнт отримає адресу заново; фізично дротовий пристрій роутер не вимикає.", "wired")


def wol_result(mac, iface):
    return result(True, f"Магічний пакет надіслано на {mac} через {iface}. Якщо ПК не вмикається, перевірте, що Wake-on-LAN увімкнено в BIOS і мережевій картці.", "wol")


def device_title(device):
    """Короткий підпис клієнта для вікон і журналу: «ім'я (ip)»."""
    name = (device.get("hostname") or "").strip()
    ip = device.get("ip") or "?"
    return f"{name} ({ip})" if name else ip


def saved_login(profiles, host):
    """Логін зі збережених підключень для цієї адреси: перевага тому, де збережено пароль. Або None."""
    host = str(host or "").strip().lower()
    mine = [p for p in profiles if str(p.get("host", "")).strip().lower() == host]
    mine.sort(key=lambda p: not p.get("has_password"))
    return mine[0]["username"] if mine else None
