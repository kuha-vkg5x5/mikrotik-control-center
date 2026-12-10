import pytest

from fw_analytics import (build_report, build_sample, deltas, group_by, history_to_csv, parse_names, peak_bucket,
                          rule_flags, sum_window, summarize_address_lists, summarize_rules, window_deltas)

WAN = ["WAN", "ether1"]


def R(**kw):
    return {"chain": "input", "action": "drop", "packets": "10", "bytes": "600", **kw}


def test_parse_names():
    assert parse_names("WAN, ether1 ,") == ["WAN", "ether1"]
    assert parse_names("") == [] and parse_names(None) == []


def test_flags_wan_by_interface_and_list():
    assert rule_flags(R(**{"in-interface": "ether1"}), WAN)["wan"]
    assert rule_flags(R(**{"in-interface-list": "wan"}), WAN)["wan"]          # регістр не важливий
    assert not rule_flags(R(**{"in-interface": "bridge"}), WAN)["wan"]
    assert not rule_flags(R(), WAN)["wan"]


def test_flags_negated_lists():
    assert rule_flags(R(**{"in-interface-list": "!LAN"}), WAN)["wan"]         # «не LAN» = ззовні
    assert not rule_flags(R(**{"in-interface-list": "!WAN"}), WAN)["wan"]


def test_flags_invalid_and_drop():
    assert rule_flags(R(**{"connection-state": "invalid"}), WAN)["invalid"]
    assert rule_flags(R(**{"connection-state": "new,Invalid"}), WAN)["invalid"]
    assert not rule_flags(R(**{"connection-state": "established,related"}), WAN)["invalid"]
    assert not rule_flags(R(action="accept"), WAN)["drop"]
    assert rule_flags(R(action="reject"), WAN)["drop"]


def test_summarize_rules():
    rules = [R(chain="input", **{"in-interface-list": "WAN"}, packets="100", comment="drop wan"),
             R(chain="forward", **{"connection-state": "invalid"}, packets="40"),
             R(chain="output", packets="5"),
             R(chain="forward", action="accept", packets="9999"),
             R(chain="forward", packets="0"),
             R(chain="prerouting", packets="3")]
    totals, top = summarize_rules(rules, WAN)
    assert totals == {"wan": 100, "invalid": 40, "input": 100, "forward": 40, "output": 5, "other": 3, "total": 148}
    assert [r["packets"] for r in top] == [100, 40, 5, 3]
    assert top[0]["comment"] == "drop wan" and top[0]["wan"]


def test_summarize_rules_garbage():
    totals, top = summarize_rules([{}, {"action": "drop", "packets": "abc"}], WAN)
    assert totals["total"] == 0 and top == []


def test_address_lists():
    entries = [{"list": "PY_BLOCKLIST", "address": "1.1.1.1"}, {"list": "PY_BLOCKLIST", "address": "2.2.2.2"},
               {"list": "ssh_stage3", "address": "3.3.3.3", "dynamic": "true"},
               {"list": "LAN-hosts", "address": "192.168.1.5"}, {"list": "random", "address": "9.9.9.9", "dynamic": True}]
    r = summarize_address_lists(entries)
    assert r["total"] == 4 and r["dynamic"] == 2
    assert list(r["by_list"])[0] == "PY_BLOCKLIST"
    assert summarize_address_lists([])["total"] == 0


def S(t, **kw):
    base = {"wan": 0, "invalid": 0, "input": 0, "forward": 0, "output": 0, "total": 0, "ips": 0}
    return {"t": t, **base, **kw}


def test_deltas_normal_and_reset():
    d = deltas([S(0, total=10, wan=5), S(60, total=30, wan=9), S(120, total=4, wan=1)])
    assert [x["total"] for x in d] == [20, 4]          # друга різниця від'ємна -> скидання лічильників
    assert [x["wan"] for x in d] == [4, 1]
    assert deltas([]) == [] and deltas([S(0)]) == []


def test_window_and_sum():
    d = deltas([S(0), S(100, total=5), S(200, total=12), S(300, total=12)])
    assert sum_window(window_deltas(d, 150))["total"] == 7
    assert sum_window([])["total"] == 0


def test_group_and_peak():
    d = deltas([S(0), S(10, total=1), S(70, total=11), S(80, total=11)])
    g = group_by(d, 60)
    assert [b["t"] for b in g] == [0, 60] and [b["total"] for b in g] == [1, 10]
    assert peak_bucket(g)["t"] == 60
    assert peak_bucket([]) is None and peak_bucket(group_by(deltas([S(0), S(5)]), 60)) is None


def test_build_sample_and_csv():
    totals = {"wan": 1, "invalid": 2, "input": 3, "forward": 4, "output": 5, "other": 0, "total": 12}
    s = build_sample(100, totals, 7)
    assert s["ips"] == 7 and s["total"] == 12
    g = group_by(deltas([S(0), S(10, total=3, wan=3, ips=2)]), 60)
    text = history_to_csv(g, lambda t: f"T{int(t)}")
    assert text.splitlines()[0].startswith("time,wan") and "T0,3,0,0,0,0,3,2" in text


def test_report():
    totals, top = summarize_rules([R(packets="50", **{"in-interface": "ether1"}, comment="wan drop")], WAN)
    lists = summarize_address_lists([{"list": "PY_BLOCKLIST", "address": "1.1.1.1"}])
    g = group_by(deltas([S(0), S(10, total=50, wan=50, input=50)]), 60)
    text = "\n".join(build_report({"wan": 50, "invalid": 0, "input": 50, "forward": 0, "output": 0, "total": 50},
                                  top, lists, g, lambda t: "10:00"))
    assert "50 пакетів" in text and "wan drop" in text and "PY_BLOCKLIST: 1" in text and "Пік: 10:00" in text


def test_report_empty():
    z = {k: 0 for k in ("wan", "invalid", "input", "forward", "output", "total")}
    text = "\n".join(build_report(z, [], summarize_address_lists([]), [], lambda t: ""))
    assert "блокувань поки немає" in text
