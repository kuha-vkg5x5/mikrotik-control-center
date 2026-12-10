"""Підготовка таблиці підключених пристроїв: кольорові крапки статусу й текст рядків.

Без мережі й вікон, тому легко тестується.
"""

DOT = "●"
ONLINE_COLOR = "#2ECC71"    # зелена крапка
OFFLINE_COLOR = "#E74C3C"   # червона крапка

HEADER = (f"{'СТАТУС':<8} | {'IP-АДРЕСА':<16} | {'MAC-АДРЕСА':<19} | "
          f"{'ІМЯ ПРИСТРОЮ (HOSTNAME)':<26} | {'ІНТЕРФЕЙС':<14} | ОСТАННІЙ ЧАС / ТИП")
SEPARATOR = "-" * 112

# Місце під крапку й пробіл перед кожним рядком; заголовок зсувається так само, щоб колонки збігались.
PREFIX = DOT + " "


def status_tag(state):
    """'online' для ONLINE, 'offline' для всього іншого (OFFLINE, ARP, невідомо)."""
    return "online" if state == "ONLINE" else "offline"


def device_text(d):
    """Текст рядка пристрою (без крапки)."""
    return (f"{d['state']:<8} | {d['ip']:<16} | {d['mac']:<19} | "
            f"{d['hostname'][:25]:<26} | {d['interface']:<14} | {d['expires']}")


def build_header():
    """Заголовок таблиці з роздільником, вирівняний під рядки з крапкою."""
    return " " * len(PREFIX) + HEADER + "\n" + SEPARATOR + "\n"


def build_rows(devices):
    """Список пар (tag, text) для кожного пристрою."""
    return [(status_tag(d["state"]), device_text(d)) for d in devices]


def build_summary(all_devices):
    """Підсумок за ВСІМА пристроями (до фільтра «Тільки ONLINE»)."""
    online = sum(1 for d in all_devices if d["state"] == "ONLINE")
    return (f"Всього записів: {len(all_devices)}  |  "
            f"{DOT} Онлайн: {online}  |  {DOT} Офлайн: {len(all_devices) - online}")
