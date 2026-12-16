import fw_blocking as fb

NAT_REDIRECT = {"chain": "dstnat", "action": "redirect", "protocol": "udp", "dst-port": "53", "packets": "120"}


def _by_title(checks, word):
    return next(c for c in checks if word in c["title"])


def test_has_port_handles_lists_and_ranges():
    assert fb.has_port({"dst-port": "53,853"}, 853)
    assert fb.has_port({"dst-port": "8000-9000"}, 9500) is False
    assert fb.has_port({"dst-port": "8000-9000"}, 8500)
    assert not fb.has_port({}, 53)


def test_dns_bypass_open_without_redirect():
    checks = fb.analyze_dns({}, [], [], [], [], [])
    assert _by_title(checks, "Обхід DNS")["status"] == fb.BAD
    assert _by_title(checks, "853")["status"] == fb.WARN
    assert _by_title(checks, "DoH")["status"] == fb.WARN


def test_dns_redirect_dot_and_doh_ok():
    filt = [{"chain": "forward", "action": "drop", "dst-port": "853", "packets": "5"},
            {"chain": "forward", "action": "drop", "dst-address-list": "doh-servers", "packets": "7"}]
    addr = [{"list": "doh-servers", "address": "1.1.1.1"}, {"list": "doh-servers", "address": "8.8.8.8"}]
    checks = fb.analyze_dns({"allow-remote-requests": "true", "servers": "1.1.1.1"}, [{}, {}], [NAT_REDIRECT], filt, [], addr)
    assert _by_title(checks, "Обхід DNS")["status"] == fb.OK and "120" in _by_title(checks, "Обхід DNS")["detail"]
    assert _by_title(checks, "853")["status"] == fb.OK
    assert _by_title(checks, "DoH")["status"] == fb.OK
    assert _by_title(checks, "DNS роутера")["status"] == fb.OK


def test_disabled_redirect_is_warning_and_doh_list_without_rule():
    checks = fb.analyze_dns({}, [], [dict(NAT_REDIRECT, disabled="true")], [], [], [{"list": "DoH", "address": "9.9.9.9"}])
    assert _by_title(checks, "вимкнене")["status"] == fb.WARN
    assert "немає" in _by_title(checks, "DoH")["title"]


def test_logging_by_separate_log_rules_counts_as_enabled():
    filt = [{"chain": "forward", "action": "log", "log-prefix": "IDS-DoT", "packets": "7"}, {"chain": "forward", "action": "drop"}]
    log = [{"topics": "system,info", "message": "x"}, {"topics": "firewall,info", "time": "10:00:01", "message": "IDS-DoT forward: in:lan"}]
    res = fb.analyze_logging(filt, [], log)
    assert res["status"] == fb.OK and res["prefixes"] == ["IDS-DoT"] and len(res["entries"]) == 1
    assert res["rules"][0]["packets"] == 7 and res["notes"] == []


def test_logging_log_yes_on_drop_and_warning_without_any():
    assert fb.analyze_logging([{"action": "drop", "log": "true"}], [], [])["status"] == fb.OK
    assert fb.analyze_logging([{"action": "drop"}], [], [])["status"] == fb.WARN
    assert fb.analyze_logging([], [], [])["status"] == fb.INFO


def test_logging_explains_empty_journal():
    filt = [{"action": "log", "log-prefix": "P", "packets": "0"}]
    assert any("жодного разу" in n for n in fb.analyze_logging(filt, [], [])["notes"])
    filt = [{"action": "log", "log-prefix": "P", "packets": "50"}]
    assert any("перезаписано" in n for n in fb.analyze_logging(filt, [], [{"topics": "system", "message": "m"}])["notes"])
    cfg = [{"topics": "critical", "action": "memory"}]
    assert any("System → Logging" in n for n in fb.analyze_logging(filt, [], [], cfg)["notes"])
    assert fb.analyze_logging(filt, [], [], [{"topics": "info", "action": "memory"}])["notes"][0].startswith("Лічильники")


def test_lists_blocking_detection_ignores_negation_and_disabled():
    addr = [{"list": "block", "address": "1.1.1.1", "dynamic": "true"}, {"list": "block", "address": "2.2.2.2"}, {"list": "friends", "address": "3.3.3.3"}]
    filt = [{"chain": "input", "action": "drop", "src-address-list": "block", "packets": "9"},
            {"chain": "input", "action": "drop", "src-address-list": "!friends", "packets": "4"},
            {"chain": "input", "action": "drop", "src-address-list": "friends", "disabled": "true"}]
    lists = {i["name"]: i for i in fb.analyze_lists(addr, filt, [])}
    assert lists["block"]["blocking"] and lists["block"]["total"] == 2 and lists["block"]["dynamic"] == 1
    assert lists["block"]["blocked_packets"] == 9
    assert not lists["friends"]["blocking"]


def test_analyze_and_render_empty_router():
    lines = fb.render(fb.analyze({}))
    styles = {s for s, _ in lines}
    assert "head" in styles and "bad" in styles
    assert any("address-list" in t for _, t in lines)


def test_render_top_rules_only_working():
    top = [{"num": 12, "chain": "input", "action": "drop", "packets": 16445, "comment": "in: drop everything else"},
           {"num": 3, "chain": "forward", "action": "drop", "packets": 0, "comment": ""}]
    lines = fb.render_top_rules(top)
    text = "\n".join(t for _, t in lines)
    assert "#12 input/drop: 16445" in text and "#3" not in text
    assert "блокувань поки немає" in "\n".join(t for _, t in fb.render_top_rules([]))
