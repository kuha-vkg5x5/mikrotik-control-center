"""Стан інтернету на роутері: розбір ping/маршрутів, історія перепадів, формати часу. Без GUI й мережі."""
import ipaddress
import json
import os
import re
import time

MAX_EVENTS = 500
PING_TARGETS = ("8.8.8.8", "1.1.1.1")


def _truthy(v):
    return v is True or str(v).lower() in ("true", "yes")


def parse_rtt(value):
    """'12ms345us' / '5ms' / '1s20ms' / 12 -> мілісекунди (float) або None."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    total, found = 0.0, False
    for num, unit in re.findall(r"(\d+(?:\.\d+)?)(ms|us|s)", str(value)):
        found = True
        total += float(num) * {"s": 1000.0, "ms": 1.0, "us": 0.001}[unit]
    return round(total, 3) if found else None


def summarize_ping(replies):
    """Відповіді /ping (список словників) -> {sent, received, avg_ms}."""
    sent = received = 0
    times = []
    for r in replies or []:
        if not isinstance(r, dict):
            continue
        try:
            sent = max(sent, int(r.get("sent", 0)))
            received = max(received, int(r.get("received", 0)))
        except (TypeError, ValueError):
            pass
        rtt = parse_rtt(r.get("time"))
        if rtt is not None:
            times.append(rtt)
    if not sent and replies:
        sent = len(replies)
    if not received and times:
        received = len(times)
    avg = round(sum(times) / len(times), 1) if times else None
    return {"sent": sent, "received": received, "avg_ms": avg}


def describe_replies(replies, limit=220):
    """Коротко, що саме відповів роутер на ping (для діагностики): кількість і перша відповідь."""
    replies = list(replies or [])
    if not replies:
        return "роутер не повернув жодної відповіді"
    first = ", ".join(f"{k}={v}" for k, v in replies[0].items()) if isinstance(replies[0], dict) else str(replies[0])
    last = replies[-1] if isinstance(replies[-1], dict) else {}
    got = f"отримано {last.get('received', '?')} з {last.get('sent', '?')}"
    text = f"{len(replies)} запис(ів), {got}; перший: {first}"
    return text if len(text) <= limit else text[:limit - 1] + "…"


def default_route(routes):
    """Активний маршрут за замовчуванням 0.0.0.0/0: {'active', 'gateway', 'interface'} або None."""
    best = None
    for r in routes or []:
        if r.get("dst-address") != "0.0.0.0/0" or _truthy(r.get("disabled")):
            continue
        info = {"active": _truthy(r.get("active")), "gateway": r.get("gateway") or "",
                "interface": r.get("immediate-gw") or r.get("gateway-status") or ""}
        if info["active"]:
            return info
        best = best or info
    return best


MAX_CONNECTIONS_SCANNED = 5000


def _is_public(ip):
    try:
        return ipaddress.ip_address(ip).is_global
    except ValueError:
        return False


def public_traffic(connections):
    """Пасивна ознака інтернету: з'єднання клієнтів із ЗОВНІШНІМИ адресами, на які вже прийшли відповіді.

    Корисно, коли провайдер блокує ICMP (пінг не відповідає, а сайти працюють).
    Повертає {'count': N, 'example': 'ip:port' або ''}.
    """
    count, example = 0, ""
    for c in list(connections or [])[:MAX_CONNECTIONS_SCANNED]:
        if not isinstance(c, dict):
            continue
        dst = str(c.get("dst-address", ""))
        host = dst.rsplit(":", 1)[0] if dst.count(":") == 1 else dst
        if not _is_public(host):
            continue
        try:
            replied = int(c.get("repl-bytes", 0) or 0) > 0
        except (TypeError, ValueError):
            replied = False
        if replied or _truthy(c.get("assured")) or str(c.get("tcp-state", "")).lower() == "established":
            count += 1
            example = example or dst
    return {"count": count, "example": example}


def evaluate(pings, routes, traffic=None):
    """pings: {адреса: summarize_ping(...)}; traffic: public_traffic(...) або None.

    Інтернет є, якщо відповів ping АБО (маршрут за замовчуванням активний і клієнти мають живі відповіді
    від зовнішніх адрес). Поле 'via': 'ping' / 'traffic' / ''.
    """
    route = default_route(routes)
    ok = {t: p for t, p in pings.items() if p.get("received", 0) > 0}
    via = "ping" if ok else ""
    if not ok and route and route["active"] and traffic and traffic.get("count", 0) > 0:
        via = "traffic"
    online = bool(via)
    sent = sum(int(p.get("sent", 0) or 0) for p in pings.values())
    got = sum(int(p.get("received", 0) or 0) for p in pings.values())
    loss = round(100.0 * (1 - got / sent)) if sent else 0
    rtts = [p["avg_ms"] for p in ok.values() if p.get("avg_ms") is not None]
    if online:
        reason = ""
    elif route is None:
        reason = "на роутері немає маршруту за замовчуванням"
    elif not route["active"]:
        reason = "маршрут за замовчуванням неактивний (WAN не працює)"
    else:
        reason = "пакети до інтернету не проходять (ping без відповіді)"
    return {"online": online, "via": via, "ping_ms": round(min(rtts), 1) if rtts else None, "loss": loss,
            "gateway": route["gateway"] if route else "", "route_active": bool(route and route["active"]),
            "reason": reason}


SLOW_MS = 150          # пінг вище цього значення вважається просадкою


def quality(status):
    """Якість зв'язку для графіка: 2 — інтернет є, 1 — просадка (втрати пакетів або великий пінг), 0 — немає."""
    if not status or not status.get("online"):
        return 0
    ping = status.get("ping_ms")
    if status.get("via") == "ping" and ((status.get("loss") or 0) > 0 and (status.get("loss") or 0) < 100
                                        or (ping is not None and ping >= SLOW_MS)):
        return 1
    return 2


# ---------- історія перепадів ----------

def internet_path(router_name, folder=None):
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", str(router_name or "router")).strip("_") or "router"
    if folder is None:
        from app_paths import data_dir
        folder = data_dir()
    return os.path.join(folder, f"internet_{safe}.json")


def load_state(path):
    """{'last_ok': ts|None, 'events': [{'t', 'up'}]}; пошкоджений/відсутній файл -> порожній стан."""
    empty = {"last_ok": None, "events": []}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        events = [e for e in data.get("events", []) if isinstance(e, dict)
                  and isinstance(e.get("t"), (int, float)) and isinstance(e.get("up"), bool)]
        last_ok = data.get("last_ok")
        return {"last_ok": last_ok if isinstance(last_ok, (int, float)) else None, "events": events}
    except (OSError, ValueError, AttributeError):
        return empty


def save_state(path, state):
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def record(state, online, now):
    """Оновлює стан новим вимірюванням. Повертає (новий_стан, змінився_статус)."""
    events = list(state.get("events", []))
    last_ok = now if online else state.get("last_ok")
    changed = not events or events[-1]["up"] != online
    if changed:
        events.append({"t": now, "up": bool(online)})
        events = events[-MAX_EVENTS:]
    return {"last_ok": last_ok, "events": events}, changed


def outages(events, now):
    """Періоди без інтернету, нові першими: [{'start', 'end' (None = триває), 'seconds'}]."""
    result, start = [], None
    for e in events:
        if not e["up"] and start is None:
            start = e["t"]
        elif e["up"] and start is not None:
            result.append({"start": start, "end": e["t"], "seconds": e["t"] - start})
            start = None
    if start is not None:
        result.append({"start": start, "end": None, "seconds": max(0, now - start)})
    return result[::-1]


def period_summary(events, now, window=86400):
    """Кількість перепадів і сумарний час без інтернету за останні window секунд."""
    since, count, total = now - window, 0, 0.0
    for o in outages(events, now):
        end = o["end"] if o["end"] is not None else now
        if end < since:
            continue
        count += 1
        total += end - max(o["start"], since)
    return {"count": count, "seconds": total}


# ---------- текст ----------

def format_duration(seconds):
    s = int(max(0, seconds))
    if s < 60:
        return f"{s} с"
    d, rem = divmod(s, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    parts = []
    if d:
        parts.append(f"{d} д")
    if h:
        parts.append(f"{h} год")
    if m and not d:
        parts.append(f"{m} хв")
    return " ".join(parts) or "менше хвилини"


def format_ts(ts):
    return time.strftime("%d.%m.%Y %H:%M:%S", time.localtime(ts))


def status_lines(status, state, now):
    """Два рядки для панелі: (головний, додатковий)."""
    if status is None:
        return "Інтернет: невідомо", "Підключіться до роутера"
    if status["online"]:
        ping = f" · пінг {status['ping_ms']} мс" if status.get("ping_ms") is not None else ""
        if status.get("via") == "traffic":
            main = "Інтернет: є (за трафіком клієнтів; ICMP-пінг роутера блокується)"
        else:
            main = "Інтернет: є" + ping
        last = "зараз"
    else:
        main = "Інтернет: НЕМАЄ" + (f" — {status['reason']}" if status.get("reason") else "")
        last = format_ts(state["last_ok"]) if state.get("last_ok") else "невідомо (програма ще не бачила інтернет)"
    s = period_summary(state.get("events", []), now)
    extra = f"Востаннє був: {last}  ·  За 24 год перепадів: {s['count']}"
    if s["count"]:
        extra += f" (разом {format_duration(s['seconds'])})"
    return main, extra
