import wan_status as ws


def route(gw, active=False, distance=1, **kw):
    return {"dst-address": "0.0.0.0/0", "gateway": gw, "active": active, "distance": distance, **kw}


def test_single_wan_active_via_immediate_gw():
    s = ws.summarize([route("192.168.1.1", True, **{"immediate-gw": "192.168.1.1%ether1"})])
    assert s["mode"] == "single" and s["active"][0]["interface"] == "ether1"
    assert s["text"] == "Активний WAN: ether1 (шлюз 192.168.1.1)" and s["level"] == "ok"


def test_pppoe_gateway_is_interface_name():
    s = ws.summarize([route("pppoe-out1", True)])
    assert s["active"][0]["interface"] == "pppoe-out1" and "pppoe-out1" in s["text"]


def test_three_wan_failover_primary_active():
    routes = [route("10.0.1.1", True, 1, **{"immediate-gw": "10.0.1.1%ether1"}),
              route("10.0.2.1", False, 2, **{"immediate-gw": "10.0.2.1%ether2"}),
              route("10.0.3.1", False, 3, **{"immediate-gw": "10.0.3.1%ether3"})]
    s = ws.summarize(routes)
    assert s["mode"] == "failover" and [w["interface"] for w in s["active"]] == ["ether1"] and not s["primary_down"]
    assert s["level"] == "ok" and "ether2 — резерв" in s["text"] and "ether3 — резерв" in s["text"]


def test_backup_wan_working_when_primary_down():
    routes = [route("10.0.1.1", False, 1, **{"gateway-status": "10.0.1.1 unreachable"}),
              route("10.0.2.1", True, 2, **{"immediate-gw": "10.0.2.1%ether2"})]
    s = ws.summarize(routes)
    assert s["primary_down"] and s["level"] == "warn" and s["text"].startswith("⚠ Працює РЕЗЕРВНИЙ WAN: ether2")
    assert "10.0.1.1 — не працює" in s["text"]


def test_balance_mode_two_active_same_distance():
    routes = [route("10.0.1.1", True, 1, **{"immediate-gw": "10.0.1.1%ether1"}),
              route("10.0.2.1", True, 1, **{"immediate-gw": "10.0.2.1%ether2"})]
    s = ws.summarize(routes)
    assert s["mode"] == "balance" and "ether1, ether2" in s["text"]


def test_ecmp_gateways_in_one_route_are_split():
    r = route("10.0.1.1,10.0.2.1", True, 1, **{"immediate-gw": "10.0.1.1%ether1,10.0.2.1%ether2"})
    s = ws.summarize([r])
    assert [w["interface"] for w in s["wans"]] == ["ether1", "ether2"] and s["mode"] == "balance"


def test_interface_without_link_is_down_and_disabled_skipped():
    routes = [route("10.0.1.1", True, 1, **{"immediate-gw": "10.0.1.1%ether1"}),
              route("10.0.2.1", False, 2, disabled="true", **{"immediate-gw": "10.0.2.1%ether2"})]
    s = ws.summarize(routes, {"ether1": False})
    assert s["wans"][0]["state"] == "down" and s["wans"][1]["state"] == "disabled"
    assert s["level"] == "warn" and "активного немає" in s["text"]


def test_no_routes_and_other_tables():
    assert ws.summarize([])["level"] == "warn"
    s = ws.summarize([route("10.0.1.1", True, 1, **{"immediate-gw": "10.0.1.1%ether1"}),
                      route("10.0.9.1", True, 1, **{"immediate-gw": "10.0.9.1%ether9", "routing-table": "to_isp2"})])
    assert [w["interface"] for w in s["active"]] == ["ether1"]
    assert any("to_isp2" in line for line in ws.detail_lines(s))


def test_ignores_non_default_routes():
    assert ws.parse_routes([{"dst-address": "10.0.0.0/8", "gateway": "x", "active": True}]) == []


def test_two_active_wans_both_shown_even_with_different_distance():
    routes = [route("10.0.1.1", True, 1, **{"immediate-gw": "10.0.1.1%ether1"}),
              route("10.0.2.1", True, 2, **{"immediate-gw": "10.0.2.1%ether2"})]
    s = ws.summarize(routes)
    assert s["mode"] == "balance" and "ether1" in s["text"] and "ether2" in s["text"]


def test_active_wan_in_other_routing_table_is_mentioned():
    routes = [route("10.0.1.1", True, 1, **{"immediate-gw": "10.0.1.1%ether1"}),
              route("10.0.9.1", True, 1, **{"immediate-gw": "10.0.9.1%ether9", "routing-table": "to_isp2"})]
    s = ws.summarize(routes)
    assert "ether1" in s["text"] and "ether9 (to_isp2)" in s["text"]
