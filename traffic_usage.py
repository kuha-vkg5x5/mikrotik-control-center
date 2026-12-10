"""Споживання трафіку: історія по годинах і днях, лічильники за день/тиждень/місяць/рік, обнулення.

Джерело даних — байтові лічильники інтерфейсу роутера (rx-byte / tx-byte). Програма додає різницю між
сусідніми вимірюваннями до поточної години й дня. Якщо роутер перезавантажувався (лічильник менший за
попередній), лічильник вважається обнуленим і береться його поточне значення.
Без GUI й мережі.
"""
import datetime
import json
import os
import re
import time

MIB = 1024 * 1024
GIB = 1024 * MIB
PERIODS = ("День", "Тиждень", "Місяць", "Рік")
KINDS = ("day", "week", "month", "year")
KIND_TITLES = {"day": "День", "week": "Тиждень", "month": "Місяць", "year": "Рік"}
HOURS_KEEP = 72
DAYS_KEEP = 400
MONTHS_UA = ("Січ", "Лют", "Бер", "Кві", "Тра", "Чер", "Лип", "Сер", "Вер", "Жов", "Лис", "Гру")
WEEKDAYS_UA = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Нд")


def new_iface():
    return {"last": None, "hours": {}, "days": {}, "counters": {}}


# ---------- ключі періодів ----------

def hour_key(ts):
    return time.strftime("%Y-%m-%d %H", time.localtime(ts))


def day_key(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def period_key(kind, ts):
    """Ключ поточного періоду для лічильника: коли він змінюється, лічильник автоматично починається з нуля."""
    d = datetime.date.fromtimestamp(ts)
    if kind == "day":
        return d.isoformat()
    if kind == "week":
        iso = d.isocalendar()
        return f"{iso[0]}-W{iso[1]:02d}"
    if kind == "month":
        return d.strftime("%Y-%m")
    if kind == "year":
        return str(d.year)
    raise ValueError(kind)


def _counter(st, kind, now):
    """Лічильник періоду (із автоматичним початком нового періоду)."""
    key = period_key(kind, now)
    c = st["counters"].get(kind)
    if not isinstance(c, dict) or c.get("key") != key:
        c = {"key": key, "rx": 0, "tx": 0, "since": now}
        st["counters"][kind] = c
    return c


# ---------- накопичення ----------

def _delta(cur, prev):
    d = cur - prev
    return d if d >= 0 else cur          # лічильник скинувся (перезавантаження роутера) — рахуємо з нуля


def add_sample(st, rx, tx, now):
    """Враховує нове значення лічильників інтерфейсу. Повертає (приріст rx, приріст tx) у байтах."""
    rx, tx = max(0, int(rx)), max(0, int(tx))
    last = st.get("last")
    d_rx, d_tx = (0, 0) if not last else (_delta(rx, last["rx"]), _delta(tx, last["tx"]))
    st["last"] = {"rx": rx, "tx": tx, "t": now}
    for kind in KINDS:
        c = _counter(st, kind, now)               # лише оновлює період
        c["rx"] += d_rx
        c["tx"] += d_tx
    if d_rx or d_tx:
        for bucket, key in ((st["hours"], hour_key(now)), (st["days"], day_key(now))):
            cur = bucket.setdefault(key, [0, 0])
            cur[0] += d_rx
            cur[1] += d_tx
    _prune(st, now)
    return d_rx, d_tx


def _prune(st, now):
    hours_cut = hour_key(now - HOURS_KEEP * 3600)
    days_cut = (datetime.date.fromtimestamp(now) - datetime.timedelta(days=DAYS_KEEP)).isoformat()
    for k in [k for k in st["hours"] if k < hours_cut]:
        del st["hours"][k]
    for k in [k for k in st["days"] if k < days_cut]:
        del st["days"][k]


def reset_counter(st, kind, now):
    """Обнуляє лічильник періоду (історія для графіка не чіпається)."""
    if kind not in KINDS:
        raise ValueError(kind)
    st["counters"][kind] = {"key": period_key(kind, now), "rx": 0, "tx": 0, "since": now}


def clear_history(st):
    """Стирає історію графіка (години й дні). Лічильники й базу для різниці лишає."""
    st["hours"].clear()
    st["days"].clear()


def counter_totals(st, now):
    """{'day': (rx, tx), 'week': ..., ...} — з урахуванням автоматичної зміни періоду."""
    return {kind: (c["rx"], c["tx"]) for kind in KINDS for c in [_counter(st, kind, now)]}


# ---------- дані для графіка ----------

def _add_months(year, month, delta):
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def buckets(st, period, now):
    """Стовпчики графіка для періоду: [{'label', 'rx', 'tx'}] від старого до нового."""
    today = datetime.date.fromtimestamp(now)
    out = []
    if period == "День":                                   # останні 24 години
        for i in range(23, -1, -1):
            t = now - i * 3600
            rx, tx = st["hours"].get(hour_key(t), (0, 0))
            out.append({"label": time.strftime("%H", time.localtime(t)), "rx": rx, "tx": tx})
    elif period in ("Тиждень", "Місяць"):                  # 7 або 30 днів
        count = 7 if period == "Тиждень" else 30
        for i in range(count - 1, -1, -1):
            d = today - datetime.timedelta(days=i)
            rx, tx = st["days"].get(d.isoformat(), (0, 0))
            label = f"{WEEKDAYS_UA[d.weekday()]}\n{d.day:02d}.{d.month:02d}" if period == "Тиждень" else f"{d.day}"
            out.append({"label": label, "rx": rx, "tx": tx})
    elif period == "Рік":                                  # 12 календарних місяців
        for i in range(11, -1, -1):
            y, m = _add_months(today.year, today.month, -i)
            prefix = f"{y}-{m:02d}-"
            rx = sum(v[0] for k, v in st["days"].items() if k.startswith(prefix))
            tx = sum(v[1] for k, v in st["days"].items() if k.startswith(prefix))
            out.append({"label": MONTHS_UA[m - 1], "rx": rx, "tx": tx})
    else:
        raise ValueError(period)
    return out


def totals(items):
    rx = sum(b["rx"] for b in items)
    tx = sum(b["tx"] for b in items)
    return rx, tx


# ---------- форматування ----------

def to_mb(nbytes):
    return nbytes / MIB


def _num(value, decimals):
    text = f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")
    return text


def format_mb(nbytes):
    """'12,3 МБ' / '1 234 МБ' (завжди в мегабайтах, як просив користувач)."""
    mb = to_mb(nbytes)
    return f"{_num(mb, 1 if mb < 100 else 0)} МБ"


def format_size(nbytes):
    """МБ, а від 1 ГБ додається дужка: '2 048 МБ (2,0 ГБ)'."""
    text = format_mb(nbytes)
    if nbytes >= GIB:
        text += f" ({_num(nbytes / GIB, 1)} ГБ)"
    return text


def card_value(nbytes):
    """Число для картки (одиниця «МБ» малюється окремо)."""
    mb = to_mb(nbytes)
    return _num(mb, 1 if mb < 100 else 0)


def axis_unit(max_bytes):
    """(підпис, дільник) осі: МБ, а для великих значень ГБ."""
    return ("ГБ", GIB) if max_bytes >= 2 * GIB else ("МБ", MIB)


# ---------- файл ----------

def usage_path(router_name, folder=None):
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", str(router_name or "router")).strip("_") or "router"
    if folder is None:
        from app_paths import data_dir
        folder = data_dir()
    return os.path.join(folder, f"traffic_{safe}.json")


def _clean_pairs(raw):
    out = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            if (isinstance(k, str) and isinstance(v, (list, tuple)) and len(v) == 2
                    and all(isinstance(n, int) and not isinstance(n, bool) and n >= 0 for n in v)):
                out[k] = [v[0], v[1]]
    return out


def _clean_iface(raw):
    st = new_iface()
    if not isinstance(raw, dict):
        return st
    last = raw.get("last")
    if (isinstance(last, dict) and all(isinstance(last.get(k), (int, float)) and not isinstance(last.get(k), bool)
                                       for k in ("rx", "tx", "t"))):
        st["last"] = {"rx": int(last["rx"]), "tx": int(last["tx"]), "t": last["t"]}
    st["hours"], st["days"] = _clean_pairs(raw.get("hours")), _clean_pairs(raw.get("days"))
    counters = raw.get("counters")
    if isinstance(counters, dict):
        for kind in KINDS:
            c = counters.get(kind)
            if (isinstance(c, dict) and isinstance(c.get("key"), str) and isinstance(c.get("since"), (int, float))
                    and all(isinstance(c.get(k), int) and not isinstance(c.get(k), bool) and c[k] >= 0
                            for k in ("rx", "tx"))):
                st["counters"][kind] = {"key": c["key"], "rx": c["rx"], "tx": c["tx"], "since": c["since"]}
    return st


def load_usage(path):
    """{'ifaces': {ім'я: стан}}; відсутній або пошкоджений файл -> порожній."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        raw = data.get("ifaces") if isinstance(data, dict) else None
        if not isinstance(raw, dict):
            return {"ifaces": {}}
        return {"ifaces": {str(k): _clean_iface(v) for k, v in raw.items()}}
    except (OSError, ValueError):
        return {"ifaces": {}}


def save_usage(path, usage):
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(usage, f)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def iface_state(usage, name):
    """Стан інтерфейсу (створює порожній, якщо його ще немає)."""
    return usage["ifaces"].setdefault(str(name), new_iface())
