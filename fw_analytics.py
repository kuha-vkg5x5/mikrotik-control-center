"""Аналітика блокувань Firewall: класифікація правил, підсумки, історія та звіт. Без мережі й вікон.

Роутер віддає лише накопичувальні лічильники (packets). Для «скільки заблоковано за годину» програма
зберігає знімки лічильників і рахує різницю між сусідніми (див. fw_history).
"""
import csv
import io

DROP_ACTIONS = {"drop", "reject", "tarpit"}
CHAINS = ("input", "forward", "output")
ATTACK_LIST_WORDS = ("block", "black", "ban", "scan", "brute", "attack", "drop", "flood", "ssh", "winbox", "wan")
DEFAULT_WAN_NAMES = "WAN, ether1, pppoe-out1"


def parse_names(text):
    """'WAN, ether1 ,' -> ['WAN', 'ether1']; None/порожнє -> []."""
    return [p.strip() for p in str(text or "").split(",") if p.strip()]


def _csv_field(value):
    return [p.strip() for p in str(value or "").split(",") if p.strip()]


def _truthy(v):
    return v is True or str(v).strip().lower() in ("true", "yes")


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def rule_flags(rule, wan_names):
    """Ознаки правила: чи це блокування, ланцюжок, чи стосується WAN, чи для invalid."""
    wan_set = {n.lower() for n in wan_names}
    wan = False
    for name in _csv_field(rule.get("in-interface")) + _csv_field(rule.get("in-interface-list")):
        if name.startswith("!"):
            # «все, крім LAN» у ланцюжку input/forward означає трафік ззовні; «!WAN» — навпаки, не WAN
            wan = wan or name[1:].lower() not in wan_set
        elif name.lower() in wan_set:
            wan = True
    states = [s.strip().lower() for s in str(rule.get("connection-state", "")).split(",")]
    return {
        "drop": str(rule.get("action", "")).lower() in DROP_ACTIONS,
        "chain": str(rule.get("chain", "")).lower(),
        "wan": wan,
        "invalid": "invalid" in states,
        "packets": _int(rule.get("packets")),
        "bytes": _int(rule.get("bytes")),
        "disabled": _truthy(rule.get("disabled")),
        "comment": str(rule.get("comment", "")),
    }


def summarize_rules(rules, wan_names):
    """Накопичені лічильники блокувань за категоріями + найактивніші правила.

    wan / invalid — «зрізи» (перетинаються з input/forward/output), а не окремі частини.
    """
    totals = {"wan": 0, "invalid": 0, "input": 0, "forward": 0, "output": 0, "other": 0, "total": 0}
    top = []
    for idx, rule in enumerate(rules):
        f = rule_flags(rule, wan_names)
        if not f["drop"] or f["packets"] <= 0:
            continue
        p = f["packets"]
        totals["total"] += p
        totals[f["chain"] if f["chain"] in CHAINS else "other"] += p
        if f["wan"]:
            totals["wan"] += p
        if f["invalid"]:
            totals["invalid"] += p
        top.append({"num": idx, "chain": f["chain"], "packets": p, "bytes": f["bytes"],
                    "wan": f["wan"], "invalid": f["invalid"], "comment": f["comment"],
                    "action": str(rule.get("action", ""))})
    top.sort(key=lambda r: r["packets"], reverse=True)
    return totals, top


def summarize_address_lists(entries):
    """Скільки IP у «списках порушників» (блок-листи, скани, брутфорс тощо)."""
    by_list = {}
    sample = []
    dynamic = 0
    for e in entries:
        name = str(e.get("list", ""))
        is_dyn = _truthy(e.get("dynamic"))
        if not (is_dyn or any(w in name.lower() for w in ATTACK_LIST_WORDS)):
            continue
        by_list[name] = by_list.get(name, 0) + 1
        dynamic += 1 if is_dyn else 0
        sample.append({"address": str(e.get("address", "")), "list": name, "timeout": str(e.get("timeout", "")),
                       "comment": str(e.get("comment", ""))})
    total = sum(by_list.values())
    by_list = dict(sorted(by_list.items(), key=lambda kv: kv[1], reverse=True))
    return {"total": total, "dynamic": dynamic, "by_list": by_list, "sample": sample}


def offender_keys(lists):
    """Ідентифікатори записів порушників («список|адреса») — для відліку від моменту скидання."""
    return {f"{e['list']}|{e['address']}" for e in lists.get("sample", [])}


def count_new_offenders(lists, baseline):
    """Скільки порушників з'явилося після скидання (записів, яких не було в baseline)."""
    base = set(baseline or ())
    return sum(1 for k in offender_keys(lists) if k not in base)


def build_sample(ts, totals, ips_total):
    """Знімок для історії."""
    return {"t": float(ts), "wan": totals["wan"], "invalid": totals["invalid"], "input": totals["input"],
            "forward": totals["forward"], "output": totals["output"], "total": totals["total"], "ips": int(ips_total)}


KEYS = ("wan", "invalid", "input", "forward", "output", "total")


def deltas(samples):
    """Різниці між сусідніми знімками. Якщо лічильник зменшився (скидання/перезавантаження) — береться нове значення."""
    out = []
    for prev, cur in zip(samples, samples[1:]):
        d = {"t": cur["t"], "ips": cur.get("ips", 0)}
        for k in KEYS:
            diff = cur.get(k, 0) - prev.get(k, 0)
            d[k] = diff if diff >= 0 else cur.get(k, 0)
        out.append(d)
    return out


def window_deltas(delta_list, since):
    return [d for d in delta_list if d["t"] >= since]


def sum_window(delta_list):
    return {k: sum(d[k] for d in delta_list) for k in KEYS}


def group_by(delta_list, bucket_seconds):
    """Групує різниці в кошики за часом: список {t, wan, ..., ips} (t — початок кошика)."""
    buckets = {}
    for d in delta_list:
        start = int(d["t"] // bucket_seconds * bucket_seconds)
        b = buckets.setdefault(start, {"t": start, **{k: 0 for k in KEYS}, "ips": 0})
        for k in KEYS:
            b[k] += d[k]
        b["ips"] = d["ips"]
    return [buckets[k] for k in sorted(buckets)]


def peak_bucket(grouped, key="total"):
    """Кошик із найбільшою кількістю заблокованого (None, якщо порожньо чи всюди 0)."""
    best = max(grouped, key=lambda b: b[key], default=None)
    return best if best and best[key] > 0 else None


def history_to_csv(grouped, time_formatter):
    """CSV-текст історії; time_formatter(ts) -> рядок часу."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["time", "wan", "invalid", "input", "forward", "output", "total", "ips_in_lists"])
    for b in grouped:
        w.writerow([time_formatter(b["t"]), b["wan"], b["invalid"], b["input"], b["forward"], b["output"],
                    b["total"], b["ips"]])
    return buf.getvalue()


def share(part, whole):
    return f"{part / whole * 100:.0f}%" if whole else "0%"


def build_report(window_totals, top_rules, lists, grouped, time_formatter, limit=5):
    """Текстовий звіт-аналітика (список рядків)."""
    t = window_totals
    lines = [f"Усього заблоковано за період: {t['total']} пакетів"]
    if t["total"]:
        lines.append(f"  з WAN: {t['wan']} ({share(t['wan'], t['total'])}), invalid: {t['invalid']} ({share(t['invalid'], t['total'])})")
        lines.append(f"  input {share(t['input'], t['total'])} · forward {share(t['forward'], t['total'])} · output {share(t['output'], t['total'])}")
    peak = peak_bucket(grouped)
    if peak:
        lines.append(f"Пік: {time_formatter(peak['t'])} — {peak['total']} пакетів")
    lines.append("")
    lines.append("Найактивніші правила (за накопиченими лічильниками):")
    if not top_rules:
        lines.append("  блокувань поки немає")
    for r in top_rules[:limit]:
        tags = "".join(f" [{x}]" for x, on in (("WAN", r["wan"]), ("invalid", r["invalid"])) if on)
        lines.append(f"  #{r['num']} {r['chain']}/{r['action']}{tags}: {r['packets']} — {r['comment'] or 'без коментаря'}")
    lines.append("")
    lines.append(f"IP у списках порушників: {lists['total']} (динамічних: {lists['dynamic']})")
    for name, cnt in list(lists["by_list"].items())[:limit]:
        lines.append(f"  {name}: {cnt}")
    return lines
