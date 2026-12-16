"""Які WAN є на роутері й через який зараз іде інтернет. Розбір маршрутів 0.0.0.0/0, без мережі й вікон.

Роутер може мати кілька WAN: резервування (різна distance — працює найменша, решта чекають),
балансування (кілька активних маршрутів з однаковою distance) або один WAN.
"""
import ipaddress

STATES = ("active", "standby", "down", "disabled")
STATE_TEXT = {"active": "АКТИВНИЙ", "standby": "резерв (очікує)", "down": "не працює", "disabled": "вимкнено"}


def _truthy(v):
    return v is True or str(v).strip().lower() in ("true", "yes")


def _is_ip(text):
    try:
        ipaddress.ip_address(str(text).strip())
        return True
    except ValueError:
        return False


def _int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _split(value):
    return [p.strip() for p in str(value or "").split(",") if p.strip()]


def _interface_of(gateway, immediate, status):
    """Назва інтерфейсу WAN: з immediate-gw ('192.168.1.1%ether1'), gateway-status ('... via ether1') або самого gateway (pppoe-out1)."""
    if "%" in immediate:
        return immediate.rsplit("%", 1)[1].strip()
    if " via " in status:
        return status.rsplit(" via ", 1)[1].strip().split(",")[0].strip()
    if gateway and not _is_ip(gateway):
        return gateway
    return ""


def parse_routes(routes, interfaces=None):
    """Маршрути за замовчуванням -> список WAN: {'interface','gateway','distance','state','table','comment','dynamic'}.

    interfaces: {назва: running(bool)} — якщо лінк інтерфейсу не піднятий, WAN вважається неробочим.
    Маршрут із кількома шлюзами через кому (ECMP) розкладається на окремі рядки.
    """
    result = []
    for r in routes or []:
        if not isinstance(r, dict) or r.get("dst-address") != "0.0.0.0/0":
            continue
        gateways = _split(r.get("gateway")) or [""]
        immediates = _split(r.get("immediate-gw"))
        status = str(r.get("gateway-status", ""))
        table = str(r.get("routing-table") or r.get("routing-mark") or "main")
        for i, gw in enumerate(gateways):
            immediate = immediates[i] if i < len(immediates) else (immediates[0] if len(immediates) == 1 else "")
            iface = _interface_of(gw, immediate, status)
            running = (interfaces or {}).get(iface)
            if _truthy(r.get("disabled")):
                state = "disabled"
            elif _truthy(r.get("active")):
                state = "active"
            elif running is False or "unreachable" in status.lower() or (not immediate and not iface and _is_ip(gw)):
                state = "down"
            else:
                state = "standby"
            if state == "active" and running is False:
                state = "down"
            result.append({"interface": iface or "?", "gateway": gw, "distance": _int(r.get("distance"), 1), "state": state,
                           "table": table, "comment": str(r.get("comment", "")), "dynamic": _truthy(r.get("dynamic"))})
    result.sort(key=lambda w: (w["table"] != "main", w["distance"], w["interface"]))
    return result


def summarize(routes, interfaces=None):
    """Підсумок: {'wans': [...], 'active': [...], 'mode', 'primary_down', 'text', 'level'} (level: ok/warn/none)."""
    wans = parse_routes(routes, interfaces)
    main = [w for w in wans if w["table"] == "main"]
    active = [w for w in main if w["state"] == "active"]
    distances = sorted({w["distance"] for w in main if w["state"] != "disabled"})
    primary_distance = distances[0] if distances else None
    if len(main) <= 1 and len(wans) <= 1:
        mode = "single"
    elif len(active) > 1:
        mode = "balance"
    else:
        mode = "failover"
    primary_down = bool(active) and primary_distance is not None and all(w["distance"] > primary_distance for w in active)
    summary = {"wans": wans, "active": active, "mode": mode, "primary_down": primary_down, "primary_distance": primary_distance}
    summary["text"], summary["level"] = panel_text(summary)
    return summary


def _name(w):
    """Як називати WAN: інтерфейс, а якщо він невідомий (шлюз недосяжний) — адреса шлюзу."""
    return w["interface"] if w["interface"] != "?" else (w["gateway"] or "?")


def _label(w):
    gw = f" (шлюз {w['gateway']})" if w["gateway"] and _is_ip(w["gateway"]) else ""
    return f"{_name(w)}{gw}"


def _policy_suffix(s):
    """Активні WAN в інших таблицях маршрутизації (політична маршрутизація за mangle/routing-mark)."""
    extra = [w for w in s["wans"] if w["table"] != "main" and w["state"] == "active"]
    if not extra:
        return ""
    return " · за правилами маршрутизації: " + ", ".join(f"{_name(w)} ({w['table']})" for w in extra)


def panel_text(s):
    text, level = _panel_text(s)
    return text + (_policy_suffix(s) if level == "ok" or s["active"] else ""), level


def _panel_text(s):
    """Рядок для панелі «Інтернет»: (текст, рівень). Рівень: ok / warn / none."""
    main = [w for w in s["wans"] if w["table"] == "main"]
    active = s["active"]
    others = [w for w in main if w not in active and w["state"] != "disabled"]
    if not s["wans"]:
        return "WAN: маршруту за замовчуванням на роутері немає", "warn"
    if not active:
        down = ", ".join(_name(w) for w in main) or "—"
        return f"WAN: активного немає (жоден не працює: {down})", "warn"
    if s["mode"] == "balance":
        names = ", ".join(_name(w) for w in active)
        return f"Активні WAN (балансування, {len(active)}): {names}", "ok"
    head = active[0]
    if s["mode"] == "single":
        return f"Активний WAN: {_label(head)}", "ok"
    rest = ", ".join(f"{_name(w)} — {STATE_TEXT[w['state']]}" for w in others)
    if s["primary_down"]:
        return f"⚠ Працює РЕЗЕРВНИЙ WAN: {_label(head)}" + (f" · інші: {rest}" if rest else ""), "warn"
    return f"Активний WAN: {_label(head)}" + (f" · інші: {rest}" if rest else ""), "ok"


def detail_lines(s):
    """Рядки для діагностики: усі маршрути за замовчуванням зі станами."""
    if not s["wans"]:
        return ["WAN: маршрутів за замовчуванням немає"]
    mode = {"single": "один WAN", "failover": "резервування", "balance": "балансування"}[s["mode"]]
    lines = [f"WAN: режим — {mode}"]
    for w in s["wans"]:
        extra = [f"distance {w['distance']}", STATE_TEXT[w["state"]]]
        if w["table"] != "main":
            extra.append(f"таблиця/марка {w['table']}")
        if w["comment"]:
            extra.append(w["comment"])
        lines.append(f"  {_name(w)}  шлюз {w['gateway'] or '—'}  " + ", ".join(extra))
    return lines
