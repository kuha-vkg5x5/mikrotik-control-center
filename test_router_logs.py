import router_logs as rl

RAW = [
    {"time": "dec/10 12:00:01", "topics": "system,info", "message": "item added by admin"},
    {"time": "12:00:05", "topics": "pppoe,ppp,error", "message": "pppoe-out1: terminating... - session closed"},
    {"time": "12:00:09", "topics": "interface,info", "message": "ether1 link down"},
    {"time": "12:01:00", "topics": "firewall,info", "message": "input: in:ether1 src-mac aa:bb"},
    {"time": "12:02:00", "topics": "system,warning", "message": "something weird"},
    {"time": "12:03:00", "topics": "", "message": "peer connected"},
    "junk",
]


def test_normalize():
    n = rl.normalize(RAW)
    assert len(n) == 6
    assert n[1]["level"] == "error" and n[4]["level"] == "warn" and n[0]["level"] == "info"
    assert n[1]["topics"] == ["pppoe", "ppp", "error"] and n[5]["topics"] == []
    assert rl.normalize(None) == []


def test_filters():
    n = rl.normalize(RAW)
    assert len(rl.filter_logs(n)) == 6
    wan = rl.filter_logs(n, "Інтернет / WAN")
    assert [e["message"] for e in wan] == ["pppoe-out1: terminating... - session closed", "ether1 link down",
                                           "peer connected"]
    assert len(rl.filter_logs(n, "Помилки й попередження")) == 2
    assert len(rl.filter_logs(n, "Firewall")) == 1
    assert len(rl.filter_logs(n, "Система")) == 2
    assert len(rl.filter_logs(n, "Невідомий фільтр")) == 6


def test_text_search_is_case_insensitive_and_checks_topics():
    n = rl.normalize(RAW)
    assert len(rl.filter_logs(n, "Усі", "LINK DOWN")) == 1
    assert len(rl.filter_logs(n, "Усі", "pppoe")) == 1
    assert len(rl.filter_logs(n, "Інтернет / WAN", "ether1")) == 1
    assert rl.filter_logs(n, "Усі", "нічого") == []


def test_format_line():
    line = rl.format_line(rl.normalize(RAW)[2])
    assert "ether1 link down" in line and "interface,info" in line
