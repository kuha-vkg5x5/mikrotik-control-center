"""Пам'ять роутера: зручні розміри (МБ/ГБ) і зайнято/вільно у відсотках."""


def format_size(num_bytes):
    """1536 -> '1.5 KB', 536870912 -> '512 MB'."""
    value = float(num_bytes or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.1f} {unit}".replace(".0 ", " ")
        value /= 1024


def usage(total, free):
    """Словник total/used/free у байтах і відсоток зайнятого (0, якщо total невідомий)."""
    try:
        total, free = int(total or 0), int(free or 0)
    except (TypeError, ValueError):
        total, free = 0, 0
    free = max(0, min(free, total))
    used = total - free
    pct = round(used / total * 100, 1) if total else 0.0
    return {"total": total, "used": used, "free": free, "pct": pct}


def detail_lines(info):
    """Три рядки для картки: всього / зайнято / вільно."""
    if not info or not info.get("total"):
        return ""
    return (f"Всього: {format_size(info['total'])}\n"
            f"Зайнято: {format_size(info['used'])}\n"
            f"Вільно: {format_size(info['free'])}")
