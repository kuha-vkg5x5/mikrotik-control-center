"""Розбір і форматування інформації про підключений роутер MikroTik.

Усі функції тут «чисті» (без мережі й вікон), тому їх легко тестувати.
"""

MB = 1024 * 1024


def _text(value):
    """Повертає рядок або «-», якщо значення порожнє."""
    if value is None:
        return "-"
    value = str(value).strip()
    return value or "-"


def _mb(value):
    """Байти -> «256 MB». Якщо значення не число, повертає «-»."""
    try:
        return f"{round(int(value) / MB)} MB"
    except (TypeError, ValueError):
        return "-"


def parse_router_info(resource, identity, routerboard):
    """Збирає з відповідей роутера словник готових до показу рядків.

    resource    — /system/resource
    identity    — /system/identity
    routerboard — /system/routerboard (на віртуальних роутерах CHR його може не бути: передайте {})
    """
    resource = resource or {}
    identity = identity or {}
    routerboard = routerboard or {}

    board = _text(resource.get("board-name"))
    model = _text(routerboard.get("model")) if routerboard.get("model") else board

    cpu_name = _text(resource.get("cpu"))
    cpu_count = _text(resource.get("cpu-count"))
    cpu_freq = _text(resource.get("cpu-frequency"))
    cpu = cpu_name
    if cpu_count != "-":
        cpu += f" x{cpu_count}"
    if cpu_freq != "-":
        cpu += f" @ {cpu_freq} MHz"

    return {
        "name": _text(identity.get("name")),
        "model": model,
        "board": board,
        "serial": _text(routerboard.get("serial-number")),
        "version": _text(resource.get("version")),
        "firmware": _text(routerboard.get("current-firmware")),
        "architecture": _text(resource.get("architecture-name")),
        "cpu": cpu,
        "uptime": _text(resource.get("uptime")),
        "ram_total": _mb(resource.get("total-memory")),
        "ram_free": _mb(resource.get("free-memory")),
        "disk_total": _mb(resource.get("total-hdd-space")),
        "disk_free": _mb(resource.get("free-hdd-space")),
    }


def format_router_summary(info):
    """Один рядок для панелі під верхнім рядком вікна."""
    return (f"{info['name']} | {info['model']} | RouterOS {info['version']} | "
            f"Uptime: {info['uptime']} | RAM: {info['ram_total']}")


def format_router_details(info):
    """Багаторядковий текст для вікна «Детальніше»."""
    lines = [
        ("Ім'я (Identity)", info["name"]),
        ("Модель", info["model"]),
        ("Плата (board)", info["board"]),
        ("Серійний номер", info["serial"]),
        ("RouterOS", info["version"]),
        ("Прошивка (firmware)", info["firmware"]),
        ("Архітектура", info["architecture"]),
        ("Процесор", info["cpu"]),
        ("Uptime", info["uptime"]),
        ("RAM (вільно / всього)", f"{info['ram_free']} / {info['ram_total']}"),
        ("Диск (вільно / всього)", f"{info['disk_free']} / {info['disk_total']}"),
    ]
    return "\n".join(f"{label}: {value}" for label, value in lines)
