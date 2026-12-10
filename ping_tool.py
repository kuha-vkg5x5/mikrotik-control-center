"""Пінг клієнтів із роутера: вибір адрес із рядків таблиць, розбір відповіді /ping, текст результату.

Без мережі й вікон, тому легко тестується.
"""
import re

from internet_status import parse_rtt

MAX_BULK = 60                      # скільки адрес максимум пінгуємо за раз у режимі «усі онлайн»
_IP = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
_HOST = re.compile(r"^(?=.*[A-Za-z])[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")


def _valid_ip(text):
    parts = text.split(".")
    return len(parts) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts)


def extract_ip(text):
    """Перша коректна IPv4-адреса в тексті або None."""
    for m in _IP.finditer(str(text or "")):
        if _valid_ip(m.group()):
            return m.group()
    return None


def normalize_host(text):
    """'1.2.3.4:51820' / '10.0.0.2/32' / ' vpn.example.com ' -> адреса для ping; некоректне -> None."""
    text = str(text or "").strip()
    if not text or text == "-":
        return None
    text = text.split("/")[0]
    if text.count(":") == 1:
        text = text.split(":")[0]
    if _valid_ip(text):
        return text
    return text if len(text) <= 253 and _HOST.match(text) else None


# ---------- вибір цілей ----------

def device_target(line):
    """Рядок таблиці пристроїв ('● ONLINE | 10.0.0.5 | MAC | ім'я | …') -> {'host','label','online'} або None."""
    parts = [p.strip() for p in str(line).lstrip("● ").split("|")]
    ip = extract_ip(parts[1]) if len(parts) > 1 else extract_ip(line)
    if not ip:
        return None
    label = parts[3] if len(parts) > 3 and parts[3] and parts[3] != "-" else ip
    return {"host": ip, "label": label, "online": parts[0] == "ONLINE"}


def device_targets(rows, only_online=True):
    """rows: [(tag, text)] із devices_view.build_rows."""
    result, seen = [], set()
    for _tag, text in rows:
        t = device_target(text)
        if t and t["host"] not in seen and (t["online"] or not only_online):
            seen.add(t["host"])
            result.append(t)
    return result[:MAX_BULK]


def tunnel_targets(row):
    """Що пінгувати для тунелю: спершу внутрішня адреса клієнта (/32), потім зовнішня адреса/ім'я."""
    found = []
    for part in str(row.get("inner", "")).split(","):
        part = part.strip()
        if "/" in part and not part.endswith("/32"):
            continue                                     # підмережа, а не одна адреса
        ip = extract_ip(part)
        if ip:
            found.append({"host": ip, "label": f"{row.get('name', '')} · тунельна адреса"})
            break
    remote = normalize_host(row.get("remote"))
    if remote and all(f["host"] != remote for f in found):
        found.append({"host": remote, "label": f"{row.get('name', '')} · зовнішня адреса"})
    return found


def tunnel_targets_all(rows, only_online=True):
    """По одній цілі (найкращій) на кожен тунель; ONLINE за замовчуванням."""
    result, seen = [], set()
    for r in rows:
        if only_online and r.get("state") != "ONLINE":
            continue
        t = tunnel_targets(r)
        if t and t[0]["host"] not in seen:
            seen.add(t[0]["host"])
            result.append({"host": t[0]["host"], "label": str(r.get("name", t[0]["host"]))})
    return result[:MAX_BULK]


# ---------- результат ----------

def parse_ping_result(replies, error=None):
    """Відповіді /ping -> {'status','sent','received','loss','min','avg','max','note'}.

    status: ok (усі відповіли), partial (частково), lost (жодної), error (роутер не зміг виконати ping).
    """
    if error:
        return {"status": "error", "sent": 0, "received": 0, "loss": 100, "min": None, "avg": None, "max": None,
                "note": str(error)}
    sent = received = 0
    times, note = [], ""
    summary = {}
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
        if r.get("status") and not note:
            note = str(r["status"])
        if any(k in r for k in ("min-rtt", "avg-rtt", "max-rtt")):
            summary = r
    if not sent and replies:
        sent = len(replies)
    if not received and times:
        received = len(times)
    mn, av, mx = (parse_rtt(summary.get(k)) for k in ("min-rtt", "avg-rtt", "max-rtt"))
    if av is None and times:
        mn, av, mx = min(times), round(sum(times) / len(times), 1), max(times)
    loss = round(100 * (sent - received) / sent) if sent else 100
    status = "lost" if received == 0 else "ok" if received >= sent else "partial"
    return {"status": status, "sent": sent, "received": received, "loss": loss, "min": mn, "avg": av, "max": mx,
            "note": note if status == "lost" else ""}


def _ms(v):
    return "-" if v is None else f"{v:g}"


def format_result(target, res):
    """(tag, text) для рядка результату: tag = good/warn/bad."""
    tag = {"ok": "good", "partial": "warn"}.get(res["status"], "bad")
    name = f"{target['label']} ({target['host']})" if target["label"] != target["host"] else target["host"]
    if res["status"] == "error":
        return tag, f"{name}\n      помилка: {res['note']}"
    text = f"{name}\n      {res['received']}/{res['sent']} відповідей, втрати {res['loss']}%"
    if res["avg"] is not None:
        text += f", мс (мін/сер/макс): {_ms(res['min'])}/{_ms(res['avg'])}/{_ms(res['max'])}"
    elif res["note"]:
        text += f" ({res['note']})"
    return tag, text
