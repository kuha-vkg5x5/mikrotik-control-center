"""Вкладка Firewall-монітор, розділ «Блокування»: обхід DNS, DoT/DoH, логування заблокованого, address-list'и.

Чиста логіка: на вхід — таблиці роутера (списки словників), на вихід — перевірки зі статусами й готовий текст.
"""

OK, WARN, BAD, INFO = "ok", "warn", "bad", "info"
ICONS = {OK: "✔", WARN: "⚠", BAD: "✖", INFO: "•"}
DROP = {"drop", "reject", "tarpit"}
LOG_LINES = 15
LIST_LINES = 30


def _truthy(v):
    return v is True or str(v).strip().lower() in ("true", "yes")


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _active(rules):
    return [r for r in rules if not _truthy(r.get("disabled"))]


def has_port(rule, port, key="dst-port"):
    """Чи містить поле портів (80,443,8000-9000) вказаний порт."""
    for part in str(rule.get(key, "")).split(","):
        part = part.strip()
        if "-" in part:
            lo, _, hi = part.partition("-")
            if lo.strip().isdigit() and hi.strip().isdigit() and int(lo) <= port <= int(hi):
                return True
        elif part == str(port):
            return True
    return False


def _packets(rules):
    return sum(_int(r.get("packets")) for r in rules)


def _check(status, title, detail):
    return {"status": status, "title": title, "detail": detail}


def _positive_lists(value):
    """Імена списків у полі address-list без заперечення (!name)."""
    return [n.strip() for n in str(value or "").split(",") if n.strip() and not n.strip().startswith("!")]


# ---------- обхід DNS / DoT / DoH ----------

def analyze_dns(dns, static, nat, filt, raw, address_list):
    redirects = [r for r in nat if str(r.get("action", "")).lower() in ("redirect", "dst-nat") and has_port(r, 53)]
    live_redirects = _active(redirects)
    dns_drops = [r for r in filt + raw if str(r.get("action", "")).lower() in DROP and has_port(r, 53)]
    dot_drops = [r for r in filt + raw if str(r.get("action", "")).lower() in DROP and has_port(r, 853)]
    live_dns_drops, live_dot = _active(dns_drops), _active(dot_drops)

    checks = []
    if live_redirects:
        checks.append(_check(OK, "Обхід DNS закрито: запити клієнтів на порт 53 перенаправляються на роутер",
                             f"правил: {len(live_redirects)}, перенаправлено пакетів: {_packets(live_redirects)}"))
    elif redirects:
        checks.append(_check(WARN, "Правило перенаправлення DNS є, але вимкнене", "увімкніть його в IP → Firewall → NAT"))
    else:
        checks.append(_check(BAD, "Обхід DNS можливий: клієнт може вказати свій DNS (наприклад 8.8.8.8)",
                             "додайте в NAT правило dstnat → redirect для udp/tcp порту 53"))
    if live_dns_drops:
        checks.append(_check(OK, "Зовнішній DNS (порт 53) блокується", f"правил: {len(live_dns_drops)}, заблоковано пакетів: {_packets(live_dns_drops)}"))
    else:
        checks.append(_check(INFO, "Окремого блокування зовнішнього DNS немає",
                             "достатньо перенаправлення, якщо воно працює" if live_redirects else "перенаправлення теж немає"))
    if live_dot:
        checks.append(_check(OK, "DNS-over-TLS (порт 853) заблоковано", f"правил: {len(live_dot)}, заблоковано пакетів: {_packets(live_dot)}"))
    else:
        checks.append(_check(WARN, "DNS-over-TLS (порт 853) не заблоковано", "пристрої можуть шифрувати DNS повз роутер"))

    doh_lists = {}
    for e in address_list:
        name = str(e.get("list", ""))
        if "doh" in name.lower():
            doh_lists[name] = doh_lists.get(name, 0) + 1
    doh_rules = []
    for r in filt + raw:
        if str(r.get("action", "")).lower() in DROP:
            if any(n in doh_lists for n in _positive_lists(r.get("dst-address-list"))):
                doh_rules.append(r)
    live_doh = _active(doh_rules)
    if live_doh:
        checks.append(_check(OK, "DNS-over-HTTPS (DoH) блокується за списком адрес",
                             f"списків: {len(doh_lists)} ({sum(doh_lists.values())} адрес), заблоковано пакетів: {_packets(live_doh)}"))
    elif doh_lists:
        checks.append(_check(WARN, "Список DoH-серверів є, але правила, що його блокує, немає",
                             "списки: " + ", ".join(f"{n} ({c})" for n, c in doh_lists.items())))
    else:
        checks.append(_check(WARN, "DNS-over-HTTPS (DoH) не блокується",
                             "браузери (Chrome, Firefox) можуть обходити DNS роутера через HTTPS на порту 443"))

    allow = _truthy(dns.get("allow-remote-requests"))
    servers = str(dns.get("servers", "") or dns.get("dynamic-servers", "") or "—")
    doh_up = str(dns.get("use-doh-server", "")).strip()
    checks.append(_check(OK if allow else WARN, "DNS роутера " + ("приймає запити клієнтів" if allow else "НЕ приймає запити клієнтів"),
                         f"сервери: {servers}; кеш: {dns.get('cache-used', '?')} КБ; статичних записів: {len(static)}"
                         + (f"; шифрований DNS роутера (DoH): {doh_up}" if doh_up else "")))
    return checks


# ---------- логування заблокованого ----------

def _is_logged(rule):
    return _truthy(rule.get("log")) or str(rule.get("action", "")).lower() == "log"


def _memory_logs_firewall(logging_cfg):
    """Чи пише роутер повідомлення firewall у журнал у пам'яті (/system/logging). None — якщо налаштувань не прочитано."""
    if not logging_cfg:
        return None
    for r in logging_cfg:
        if _truthy(r.get("disabled")) or str(r.get("action", "")).lower() != "memory":
            continue
        topics = [t.strip().lower() for t in str(r.get("topics", "")).split(",") if t.strip()]
        if "!firewall" in topics:
            continue
        if "firewall" in topics or "info" in topics or not topics:
            return True
    return False


def analyze_logging(filt, raw, log_entries, logging_cfg=()):
    rules = [("filter", r) for r in filt] + [("raw", r) for r in raw]
    drops = [(t, r) for t, r in rules if str(r.get("action", "")).lower() in DROP and not _truthy(r.get("disabled"))]
    logging_rules = [(t, r) for t, r in rules if _is_logged(r) and not _truthy(r.get("disabled"))]
    log_actions = [x for x in logging_rules if str(x[1].get("action", "")).lower() == "log"]
    logged_drops = [x for x in logging_rules if str(x[1].get("action", "")).lower() in DROP]
    packets = _packets([r for _, r in logging_rules])
    prefixes = sorted({str(r.get("log-prefix", "")).strip() for _, r in logging_rules if str(r.get("log-prefix", "")).strip()})
    if logging_rules:
        status = OK
        text = (f"логування увімкнено: {len(log_actions)} правил-логерів (action=log) і {len(logged_drops)} блокувань з log=yes; "
                f"спрацювань: {packets}")
    elif drops:
        status = WARN
        text = f"жодне з {len(drops)} правил блокування не пише в журнал (додайте правило action=log або log=yes)"
    else:
        status, text = INFO, "правил блокування немає"
    top = sorted(logging_rules, key=lambda x: _int(x[1].get("packets")), reverse=True)[:8]
    rules_view = [{"where": f"{t}/{r.get('chain', '?')}", "action": str(r.get("action", "")), "prefix": str(r.get("log-prefix", "")).strip(),
                   "packets": _int(r.get("packets"))} for t, r in top]
    prefix_set = tuple(prefixes)
    entries = [e for e in log_entries if "firewall" in str(e.get("topics", "")).lower()
               or (prefix_set and str(e.get("message", "")).startswith(prefix_set))]
    shown = [{"time": str(e.get("time", "")), "message": str(e.get("message", ""))} for e in entries[-LOG_LINES:]]
    shown.reverse()
    mem = _memory_logs_firewall(logging_cfg)
    notes = []
    if mem is False:
        notes.append("У System → Logging немає правила, що пише firewall/info у пам'ять (memory): записи не потраплятимуть у журнал.")
    if logging_rules and packets == 0:
        notes.append("Правила логування є, але ще жодного разу не спрацювали (лічильник 0): у журналі нічого й не буде.")
    if logging_rules and packets > 0 and not entries:
        notes.append(f"Лічильники показують {packets} спрацювань, але в журналі пам'яті записів немає: журнал, імовірно, вже перезаписано "
                     "(він невеликий) або налаштовано вивід в інше місце. Збільште ліміт у System → Logging → memory-lines.")
    return {"status": status, "summary": text, "prefixes": prefixes, "logging_rules": len(logging_rules), "rules": rules_view,
            "entries": shown, "entries_total": len(entries), "log_read": len(log_entries), "notes": notes}


# ---------- address-list (блок-листи) ----------

def analyze_lists(address_list, filt, raw):
    lists = {}
    for e in address_list:
        item = lists.setdefault(str(e.get("list", "")), {"name": str(e.get("list", "")), "total": 0, "dynamic": 0, "rules": [], "blocked_packets": 0})
        item["total"] += 1
        item["dynamic"] += 1 if _truthy(e.get("dynamic")) else 0
    for table, rules in (("filter", filt), ("raw", raw)):
        for r in rules:
            if str(r.get("action", "")).lower() not in DROP or _truthy(r.get("disabled")):
                continue
            for field, side in (("src-address-list", "від"), ("dst-address-list", "до")):
                for name in _positive_lists(r.get(field)):
                    if name in lists:
                        lists[name]["rules"].append(f"{table}/{r.get('chain', '?')} {r.get('action')} ({side} списку)")
                        lists[name]["blocked_packets"] += _int(r.get("packets"))
    out = list(lists.values())
    for item in out:
        item["blocking"] = bool(item["rules"])
    out.sort(key=lambda i: (not i["blocking"], -i["total"], i["name"]))
    return out


def analyze(snapshot):
    filt, raw = snapshot.get("filter", []), snapshot.get("raw", [])
    return {
        "dns": analyze_dns(snapshot.get("dns", {}), snapshot.get("dns_static", []), snapshot.get("nat", []), filt, raw, snapshot.get("address_list", [])),
        "logging": analyze_logging(filt, raw, snapshot.get("log", []), snapshot.get("logging_cfg", [])),
        "lists": analyze_lists(snapshot.get("address_list", []), filt, raw),
    }


# ---------- текст для вкладки ----------

def render(analysis):
    """Список рядків (стиль, текст). Стилі: head, ok, warn, bad, info, text."""
    lines = [("head", "ОБХІД DNS, DoT і DoH")]
    for c in analysis["dns"]:
        lines.append((c["status"], f"{ICONS[c['status']]} {c['title']}"))
        lines.append(("text", f"    {c['detail']}"))
    lg = analysis["logging"]
    lines += [("text", ""), ("head", "ЛОГУВАННЯ ЗАБЛОКОВАНОГО ТРАФІКУ"), (lg["status"], f"{ICONS[lg['status']]} {lg['summary']}")]
    for r in lg["rules"]:
        what = f"«{r['prefix']}»" if r["prefix"] else r["action"]
        lines.append(("text", f"    {what}  ({r['where']}, {r['action']}) — спрацювань: {r['packets']}"))
    for note in lg["notes"]:
        lines.append(("warn", f"{ICONS[WARN]} {note}"))
    if lg["entries"]:
        lines.append(("text", f"    останні записи firewall у журналі (усього {lg['entries_total']}, прочитано записів журналу: {lg['log_read']}):"))
        lines += [("text", f"      {e['time']}  {e['message']}") for e in lg["entries"]]
    else:
        lines.append(("text", f"    записів firewall у журналі немає (прочитано записів журналу: {lg['log_read']})"))
    lines += [("text", ""), ("head", "ADDRESS LIST (БЛОК-ЛИСТИ)")]
    if not analysis["lists"]:
        lines.append((INFO, f"{ICONS[INFO]} address-list'ів на роутері немає"))
    for item in analysis["lists"][:LIST_LINES]:
        dyn = f", динамічних {item['dynamic']}" if item["dynamic"] else ""
        if item["blocking"]:
            lines.append((OK, f"{ICONS[OK]} {item['name']}: {item['total']} адрес{dyn}; блокується, пакетів: {item['blocked_packets']}"))
            lines += [("text", f"      {r}") for r in sorted(set(item["rules"]))]
        else:
            lines.append((INFO, f"{ICONS[INFO]} {item['name']}: {item['total']} адрес{dyn}; правила блокування немає (список лише позначає адреси)"))
    if len(analysis["lists"]) > LIST_LINES:
        lines.append(("text", f"    ... і ще списків: {len(analysis['lists']) - LIST_LINES}"))
    return lines


def render_top_rules(top, limit=8):
    """Найактивніші правила блокування, що реально працюють (packets > 0): список (стиль, текст)."""
    lines = [("text", ""), ("head", "ПРАВИЛА, ЯКІ ПРАЦЮЮТЬ")]
    active = [r for r in top if r.get("packets", 0) > 0][:limit]
    if not active:
        lines.append(("info", f"{ICONS[INFO]} блокувань поки немає"))
    for r in active:
        tail = f" — {r['comment']}" if r.get("comment") else ""
        lines.append(("ok", f"{ICONS[OK]} #{r['num']} {r['chain']}/{r['action']}: {r['packets']} пакетів{tail}"))
    return lines
