"""Журнал роутера (/log): нормалізація, фільтри й форматування. Без GUI й мережі."""

FILTERS = {
    "Усі": None,
    "Інтернет / WAN": {"pppoe", "ppp", "dhcp", "interface", "dns", "route", "wireguard", "l2tp", "ovpn", "sstp"},
    "Помилки й попередження": {"error", "critical", "warning"},
    "Firewall": {"firewall"},
    "Система": {"system", "account", "script"},
}
INTERNET_WORDS = ("link down", "link up", "disconnected", "connected", "terminating", "authentication failed")


def normalize(entries):
    """Записи /log -> [{'time', 'topics' (список), 'message', 'level'}] у порядку роутера (старі першими)."""
    out = []
    for e in entries or []:
        if not isinstance(e, dict):
            continue
        topics = [t.strip().lower() for t in str(e.get("topics", "")).split(",") if t.strip()]
        level = "error" if {"error", "critical"} & set(topics) else "warn" if "warning" in topics else "info"
        out.append({"time": str(e.get("time", "")), "topics": topics, "message": str(e.get("message", "")),
                    "level": level})
    return out


def filter_logs(entries, filter_label="Усі", text=""):
    topics = FILTERS.get(filter_label)
    text = (text or "").strip().lower()
    result = []
    for e in entries:
        if topics is not None:
            hit = bool(topics & set(e["topics"]))
            if filter_label == "Інтернет / WAN" and not hit:
                hit = any(w in e["message"].lower() for w in INTERNET_WORDS)
            if not hit:
                continue
        if text and text not in e["message"].lower() and text not in ",".join(e["topics"]):
            continue
        result.append(e)
    return result


def format_line(e):
    return f"{e['time']:<16} {','.join(e['topics']):<22} {e['message']}"
