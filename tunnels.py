"""VPN-тунелі: WireGuard, L2TP та EoIP. Чиста логіка (розбір таблиць RouterOS і текст для таблиці).

Без мережі й вікон, тому легко тестується.
"""
import re

PROTOCOLS = ("WireGuard", "L2TP", "EoIP")
HANDSHAKE_ALIVE_SECONDS = 180   # WireGuard: рукостискання новіше за 3 хв = пір на зв'язку

ONLINE, OFFLINE, DISABLED = "ONLINE", "OFFLINE", "DISABLED"

_DURATION_PART = re.compile(r"(\d+)([wdhms])")
_UNITS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_duration(text):
    """'1d2h3m4s' / '3m20s' / '01:02:03' -> секунди; порожнє, 'never' чи сміття -> None."""
    if text is None:
        return None
    text = str(text).strip().lower()
    if not text or text == "never":
        return None
    if re.fullmatch(r"\d+:\d{2}:\d{2}", text):
        h, m, s = (int(x) for x in text.split(":"))
        return h * 3600 + m * 60 + s
    if not re.fullmatch(r"(\d+[wdhms])+", text):
        return None
    return sum(int(n) * _UNITS[u] for n, u in _DURATION_PART.findall(text))


def format_duration(seconds):
    """Секунди -> коротко: '2d 3h', '5m 10s', '12s'; None -> '-'."""
    if seconds is None:
        return "-"
    seconds = int(seconds)
    parts = []
    for name, size in (("d", 86400), ("h", 3600), ("m", 60), ("s", 1)):
        if seconds >= size:
            parts.append(f"{seconds // size}{name}")
            seconds %= size
    return " ".join(parts[:2]) if parts else "0s"


def format_bytes(value):
    try:
        n = float(value)
    except (TypeError, ValueError):
        return "-"
    if n < 0:
        return "-"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{int(n)} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def _truthy(v):
    return v is True or str(v).strip().lower() in ("true", "yes")


def _join(host, port):
    if not host:
        return "-"
    return f"{host}:{port}" if port else str(host)


def _short_key(key):
    key = str(key or "")
    return key[:8] + "…" if len(key) > 8 else key


def _row(proto, role, name, remote, inner, state, since, rx=None, tx=None, key=None):
    return {"proto": proto, "role": role, "name": name or "-", "remote": remote or "-", "inner": inner or "-",
            "state": state, "since": since, "rx": rx, "tx": tx, "key": key or f"{proto}:{name}"}


def wireguard_rows(peers):
    rows = []
    for p in peers:
        name = p.get("comment") or p.get("name") or _short_key(p.get("public-key")) or "-"
        hs = parse_duration(p.get("last-handshake"))
        if _truthy(p.get("disabled")):
            state = DISABLED
        elif hs is not None and hs <= HANDSHAKE_ALIVE_SECONDS:
            state = ONLINE
        else:
            state = OFFLINE
        remote = _join(p.get("current-endpoint-address") or p.get("endpoint-address"),
                       p.get("current-endpoint-port") or p.get("endpoint-port"))
        since = f"handshake {format_duration(hs)} тому" if hs is not None else "handshake: ніколи"
        rows.append(_row("WireGuard", "Пір", name, remote, p.get("allowed-address"), state, since,
                         p.get("rx"), p.get("tx"), f"wg:{p.get('interface','')}:{p.get('public-key') or name}"))
    return rows


def l2tp_rows(active, clients):
    """active — /ppp/active (беремо лише service=l2tp); clients — /interface/l2tp-client."""
    rows = []
    for a in active:
        if str(a.get("service", "")).lower() != "l2tp":
            continue
        rows.append(_row("L2TP", "Клієнт сервера", a.get("name"), a.get("caller-id"), a.get("address"),
                         ONLINE, f"аптайм {format_duration(parse_duration(a.get('uptime')))}",
                         key=f"l2tp-srv:{a.get('name')}:{a.get('caller-id')}"))
    for c in clients:
        if _truthy(c.get("disabled")):
            state = DISABLED
        else:
            state = ONLINE if _truthy(c.get("running")) else OFFLINE
        rows.append(_row("L2TP", "Підключення до", c.get("name"), c.get("connect-to"), c.get("user"), state,
                         "-", key=f"l2tp-cli:{c.get('name')}"))
    return rows


def eoip_rows(tunnels):
    rows = []
    for t in tunnels:
        if _truthy(t.get("disabled")):
            state = DISABLED
        else:
            state = ONLINE if _truthy(t.get("running")) else OFFLINE
        inner = f"id {t.get('tunnel-id')}" if t.get("tunnel-id") not in (None, "") else "-"
        rows.append(_row("EoIP", "Тунель", t.get("comment") or t.get("name"), t.get("remote-address"),
                         inner, state, "-", key=f"eoip:{t.get('name')}"))
    return rows


def build_tunnel_rows(wg_peers, ppp_active, l2tp_clients, eoip):
    return wireguard_rows(wg_peers) + l2tp_rows(ppp_active, l2tp_clients) + eoip_rows(eoip)


def filter_rows(rows, proto):
    """proto: назва протоколу або 'Всі'/None."""
    if not proto or proto in ("Всі", "All"):
        return list(rows)
    return [r for r in rows if r["proto"] == proto]


def count_states(rows):
    online = sum(1 for r in rows if r["state"] == ONLINE)
    return {"total": len(rows), "online": online, "offline": len(rows) - online}


def row_tag(row):
    return "online" if row["state"] == ONLINE else ("disabled" if row["state"] == DISABLED else "offline")


HEADER = (f"{'СТАТУС':<9} | {'ПРОТОКОЛ':<10} | {'РОЛЬ':<15} | {'ІМ’Я':<22} | {'ВІДДАЛЕНА АДРЕСА':<24} | "
          f"{'ВНУТРІШНЯ / КОРИСТУВАЧ':<26} | {'ЧАС':<22} | RX / TX")


def row_text(r):
    traffic = f"{format_bytes(r['rx'])} / {format_bytes(r['tx'])}" if r["rx"] is not None or r["tx"] is not None else "-"
    return (f"{r['state']:<9} | {r['proto']:<10} | {r['role']:<15} | {r['name'][:21]:<22} | {r['remote'][:23]:<24} | "
            f"{r['inner'][:25]:<26} | {r['since'][:21]:<22} | {traffic}")


def diff_tunnels(old, new):
    """Події між двома списками рядків: [(kind, text)], kind = good/bad/warn. old=None -> []."""
    if old is None:
        return []
    o = {r["key"]: r for r in old}
    n = {r["key"]: r for r in new}
    events = []
    for k, r in n.items():
        label = f"{r['proto']} {r['name']}"
        if k not in o:
            events.append(("good" if r["state"] == ONLINE else "warn", f"{label}: з'явився ({r['state']})"))
        elif o[k]["state"] != r["state"]:
            events.append(("good" if r["state"] == ONLINE else "bad", f"{label}: {o[k]['state']} → {r['state']}"))
    for k, r in o.items():
        if k not in n:
            events.append(("bad", f"{r['proto']} {r['name']}: зник зі списку"))
    return events
