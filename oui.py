"""Визначення виробника пристрою за MAC-адресою (таблиця IEEE OUI у файлі oui.csv)."""
import os

from resources import resource_path

_TABLE = None


def normalize_mac(mac):
    """'aa:bb-CC.dd:ee:ff' -> 'AABBCCDDEEFF'. Якщо це не MAC, повертає None."""
    if not isinstance(mac, str):
        return None
    digits = "".join(ch for ch in mac.upper() if ch not in ":-. ")
    if len(digits) != 12 or any(ch not in "0123456789ABCDEF" for ch in digits):
        return None
    return digits


def is_private_mac(mac):
    """MAC із прапорцем «локально адміністрований»: так телефони приховують справжній MAC."""
    digits = normalize_mac(mac)
    return bool(digits) and bool(int(digits[:2], 16) & 0x02)


def load_oui(path):
    """Читає CSV (рядки 'ПРЕФІКС;Виробник'). Якщо файлу немає, повертає порожню таблицю."""
    table = {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or ";" not in line:
                    continue
                prefix, vendor = line.split(";", 1)
                table[prefix.upper()] = vendor
    except OSError:
        pass
    return table


def lookup_vendor(mac, table=None):
    """Виробник за MAC або None (невідомий виробник, приватний MAC, некоректна адреса)."""
    digits = normalize_mac(mac)
    if not digits or is_private_mac(digits):
        return None
    global _TABLE
    if table is None:
        if _TABLE is None:
            _TABLE = load_oui(resource_path("oui.csv"))
        table = _TABLE
    return table.get(digits[:6])
