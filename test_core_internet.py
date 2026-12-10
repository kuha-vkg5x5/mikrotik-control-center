from core_mikrotik import MikroTikManager


class Api:
    def __init__(self, tables, ping):
        self.tables, self.ping, self.calls = tables, ping, []

    def path(self, *parts):
        data = self.tables[parts]
        if isinstance(data, Exception):
            raise data
        return iter(data)

    def rawCmd(self, cmd, *words):
        if self.tables.get("rawCmd_error"):
            raise RuntimeError("rawCmd boom")
        if cmd == "/interface/print":
            name = words[0].split("=", 1)[1] if words else None
            return iter([r for r in self.tables.get(("interface",), []) if name is None or r.get("name") == name])
        return iter([r for r in self.tables.get(("ip", "route"), []) if r.get("dst-address") == "0.0.0.0/0"])

    def __call__(self, cmd, **kw):
        self.calls.append((cmd, kw.get("address")))
        result = self.ping(kw.get("address"))
        if isinstance(result, Exception):
            raise result
        return iter(result)


def make(tables, ping):
    mt = MikroTikManager()
    mt.api = Api(tables, ping)
    return mt


ROUTE = [{"dst-address": "0.0.0.0/0", "gateway": "9.9.9.9", "active": True}]
BASE = {("ip", "route"): ROUTE, ("system", "identity"): [{"name": "GW"}]}
GOOD = [{"sent": "1", "received": "1", "time": "9ms"}, {"sent": "2", "received": "2", "time": "11ms"}]
LOST = [{"sent": "2", "received": "0", "status": "timeout"}]


def test_online_pings_only_first_target():
    mt = make(BASE, lambda a: GOOD)
    s = mt.get_internet_status()
    assert s["online"] and s["ping_ms"] == 10.0 and s["router_name"] == "GW" and s["gateway"] == "9.9.9.9"
    assert len(mt.api.calls) == 1


def test_second_target_used_when_first_lost():
    mt = make(BASE, lambda a: GOOD if a == "1.1.1.1" else LOST)
    assert mt.get_internet_status()["online"]
    assert [c[1] for c in mt.api.calls] == ["8.8.8.8", "1.1.1.1"]


def test_offline_with_reason():
    mt = make(BASE, lambda a: LOST)
    s = mt.get_internet_status()
    assert not s["online"] and "ping" in s["reason"]


def test_ping_exception_means_offline_not_crash():
    mt = make({("ip", "route"): [], ("system", "identity"): []}, lambda a: RuntimeError("no route to host"))
    s = mt.get_internet_status()
    assert not s["online"] and "маршруту" in s["reason"] and s["router_name"] == "router"


def test_missing_tables_are_ok():
    mt = make({}, lambda a: GOOD)
    s = mt.get_internet_status()
    assert s["online"] and s["gateway"] == ""


def test_router_logs_limit_and_normalize():
    logs = [{"time": f"12:00:{i:02d}", "topics": "system,info", "message": f"m{i}"} for i in range(10)]
    mt = make({("log",): logs}, lambda a: GOOD)
    got = mt.get_router_logs(limit=3)
    assert [e["message"] for e in got] == ["m7", "m8", "m9"]
    assert mt.get_router_logs(limit=0)[0]["message"] == "m0"
    assert make({}, lambda a: GOOD).get_router_logs() == []


def test_ping_host_ok_lost_and_errors():
    mt = make(BASE, lambda a: [{"sent": "4", "received": "4", "time": "2ms"}])
    r = mt.ping_host("10.0.0.5:80", count=4)
    assert r["status"] == "ok" and mt.api.calls == [("/ping", "10.0.0.5")]
    assert make(BASE, lambda a: LOST).ping_host("10.0.0.5")["status"] == "lost"
    err = make(BASE, lambda a: RuntimeError("no such item")).ping_host("10.0.0.5")
    assert err["status"] == "error" and "no such item" in err["note"]
    bad_mt = make(BASE, lambda a: GOOD)
    assert bad_mt.ping_host("bad host;")["status"] == "error" and bad_mt.api.calls == []


def test_status_has_diagnostic_details():
    s = make(BASE, lambda a: LOST).get_internet_status()
    assert s["details"][0].startswith("ping 8.8.8.8:") and any("маршрутів" in d for d in s["details"])
    err = make(BASE, lambda a: RuntimeError("boom")).get_internet_status()
    assert "помилка роутера — boom" in err["details"][0]


def test_route_read_falls_back_to_full_table_and_reports_errors():
    t = dict(BASE); t["rawCmd_error"] = True
    s = make(t, lambda a: GOOD).get_internet_status()
    assert s["gateway"] == "9.9.9.9"                      # запасний шлях спрацював
    assert any("маршрутів 0.0.0.0/0: 1" in d for d in s["details"])
    broken = {("ip", "route"): RuntimeError("table boom"), ("system", "identity"): [], "rawCmd_error": True}
    s = make(broken, lambda a: LOST).get_internet_status()
    assert any("не вдалося прочитати" in d and "table boom" in d for d in s["details"])
    assert "маршруту" in s["reason"]


def test_blocked_icmp_but_client_traffic_means_online():
    t = dict(BASE)
    t[("ip", "firewall", "connection")] = [{"dst-address": "142.250.1.1:443", "repl-bytes": "900"}]
    s = make(t, lambda a: LOST).get_internet_status()
    assert s["online"] and s["via"] == "traffic"
    assert any("з'єднань із зовнішніми адресами" in d and "1" in d for d in s["details"])


def test_no_connections_table_still_offline_and_reported():
    s = make(BASE, lambda a: LOST).get_internet_status()       # таблиці з'єднань у фейку немає -> KeyError
    assert not s["online"] and any("таблиця з'єднань" in d for d in s["details"])


def test_connections_not_read_when_ping_ok():
    mt = make(BASE, lambda a: GOOD)
    assert mt.get_internet_status()["via"] == "ping"


def test_interface_counters():
    t = dict(BASE)
    t[("interface",)] = [{"name": "ether1", "rx-byte": "1000", "tx-byte": "2000"}, {"name": "LAN1", "rx-byte": "5", "tx-byte": "6"}]
    mt = make(t, lambda a: GOOD)
    assert mt.get_interface_counters("ether1") == {"rx": 1000, "tx": 2000, "router_name": "GW"}
    assert mt.get_interface_counters("nope") is None
    broken = dict(t); broken["rawCmd_error"] = True               # запасний шлях через повну таблицю
    assert make(broken, lambda a: GOOD).get_interface_counters("LAN1")["rx"] == 5
    bad = {("interface",): [{"name": "x", "rx-byte": "abc"}], ("system", "identity"): []}
    assert make(bad, lambda a: GOOD).get_interface_counters("x") is None
    assert make({}, lambda a: GOOD).get_interface_counters("x") is None
