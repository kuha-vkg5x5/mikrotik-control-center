import pytest

from netmodel import (build_device_list, build_topology, device_key, device_title,
                      diff_devices, enrich_devices, port_kind)

OUI = {"3C0754": "Apple", "4C5E0C": "MikroTik"}


# --- build_device_list: поведінка, яка раніше була в get_connected_devices ---

def test_bound_lease_is_online():
    devs = build_device_list([{"address": "10.0.0.5", "mac-address": "AA:AA:AA:AA:AA:01",
                               "status": "bound", "host-name": "phone"}], [])
    assert devs[0]["state"] == "ONLINE" and devs[0]["hostname"] == "phone"


def test_waiting_lease_without_arp_is_offline():
    devs = build_device_list([{"address": "10.0.0.5", "status": "waiting"}], [])
    assert devs[0]["state"] == "OFFLINE"


def test_waiting_lease_with_complete_arp_is_online_and_takes_interface_from_arp():
    devs = build_device_list(
        [{"address": "10.0.0.5", "status": "waiting", "server": "dhcp1"}],
        [{"address": "10.0.0.5", "mac-address": "AA:AA:AA:AA:AA:01", "interface": "bridge", "complete": True}])
    assert devs[0]["state"] == "ONLINE" and devs[0]["interface"] == "bridge"


def test_hostname_falls_back_to_comment_then_placeholder():
    devs = build_device_list([{"address": "10.0.0.1", "comment": "printer room"},
                              {"address": "10.0.0.2"}], [])
    assert devs[0]["hostname"] == "printer room"
    assert devs[1]["hostname"] == "(без імені)"


def test_arp_only_devices_are_added_and_disabled_ones_skipped():
    devs = build_device_list([], [
        {"address": "10.0.0.7", "mac-address": "AA:AA:AA:AA:AA:07", "interface": "bridge", "complete": True},
        {"address": "10.0.0.8", "mac-address": "AA:AA:AA:AA:AA:08", "interface": "bridge", "complete": False},
        {"address": "10.0.0.9", "mac-address": "AA:AA:AA:AA:AA:09", "disabled": True}])
    assert [(d["ip"], d["state"]) for d in devs] == [("10.0.0.7", "ONLINE"), ("10.0.0.8", "ARP")]


def test_devices_are_sorted_numerically_by_ip():
    devs = build_device_list([{"address": "10.0.0.10"}, {"address": "10.0.0.2"}, {"address": "10.0.0.100"}], [])
    assert [d["ip"] for d in devs] == ["10.0.0.2", "10.0.0.10", "10.0.0.100"]


def test_lease_without_address_is_skipped_and_static_lease_marked():
    devs = build_device_list([{"status": "bound"}, {"address": "10.0.0.3", "dynamic": False}], [])
    assert len(devs) == 1 and devs[0]["expires"] == "static"


# --- enrich_devices ---

def base(ip="10.0.0.5", mac="3C:07:54:00:00:01", host="iPhone-Olga", state="OFFLINE", iface="bridge"):
    return {"ip": ip, "mac": mac, "hostname": host, "interface": iface, "state": state, "expires": "9m"}


def test_enrich_adds_recognition_and_key():
    d = enrich_devices([base()], oui_table=OUI)[0]
    assert d["type"] == "phone" and d["vendor"] == "Apple"
    assert d["key"] == "3C0754000001"


def test_port_comes_from_bridge_host_table():
    hosts = [{"mac-address": "3c:07:54:00:00:01", "on-interface": "ether3", "local": "false"}]
    assert enrich_devices([base()], bridge_hosts=hosts, oui_table=OUI)[0]["port"] == "ether3"


def test_local_bridge_hosts_are_ignored():
    hosts = [{"mac-address": "3C:07:54:00:00:01", "on-interface": "ether3", "local": "true"}]
    assert enrich_devices([base()], bridge_hosts=hosts, oui_table=OUI)[0]["port"] == "bridge"


def test_port_falls_back_to_arp_interface_then_dash():
    assert enrich_devices([base()], oui_table=OUI)[0]["port"] == "bridge"
    assert enrich_devices([base(iface="")], oui_table=OUI)[0]["port"] == "-"


def test_wifi_client_sets_port_signal_rates_and_forces_online():
    wifi = [{"mac-address": "3C:07:54:00:00:01", "interface": "wlan1", "signal": "-61",
             "tx-rate": "866Mbps", "rx-rate": "780Mbps", "uptime": "1h2m"}]
    d = enrich_devices([base(state="OFFLINE")], wifi_clients=wifi, oui_table=OUI)[0]
    assert (d["port"], d["signal"], d["tx_rate"], d["state"]) == ("wlan1", "-61 dBm", "866Mbps", "ONLINE")
    assert d["wifi_uptime"] == "1h2m"


def test_old_routeros_signal_format_is_kept_as_is():
    wifi = [{"mac-address": "3C:07:54:00:00:01", "interface": "wlan1", "signal-strength": "-65@5GHz"}]
    assert enrich_devices([base()], wifi_clients=wifi, oui_table=OUI)[0]["signal"] == "-65@5GHz"


def test_wired_device_has_dashes_for_wifi_fields():
    d = enrich_devices([base()], oui_table=OUI)[0]
    assert (d["signal"], d["tx_rate"], d["rx_rate"], d["wifi_uptime"]) == ("-", "-", "-", "-")


def test_device_without_mac_uses_ip_as_key():
    assert device_key({"mac": "-", "ip": "10.0.0.9"}) == "10.0.0.9"


def test_enrich_does_not_modify_input():
    src = base()
    enrich_devices([src], oui_table=OUI)
    assert "port" not in src


# --- підписи й порти ---

def test_title_prefers_hostname_then_vendor_then_ip():
    assert device_title({"hostname": "iPhone", "ip": "10.0.0.5", "vendor": "Apple"}) == "iPhone (10.0.0.5)"
    assert device_title({"hostname": "(без імені)", "ip": "10.0.0.5", "vendor": "Apple"}) == "Apple (10.0.0.5)"
    assert device_title({"hostname": "(без імені)", "ip": "10.0.0.5", "vendor": "-"}) == "10.0.0.5"
    assert device_title({"hostname": "(Static IP / ARP)", "ip": "10.0.0.5", "vendor": "Приватний MAC"}) == "10.0.0.5"


@pytest.mark.parametrize("name,kind", [("wlan1", "wifi"), ("wifi2", "wifi"), ("ether2", "ethernet"),
                                       ("sfp-sfpplus1", "ethernet"), ("bridge", "other"), ("", "other"), (None, "other")])
def test_port_kind(name, kind):
    assert port_kind(name) == kind


# --- топологія ---

def test_topology_groups_devices_by_port_and_counts_online():
    devs = enrich_devices([base("10.0.0.1", "3C:07:54:00:00:01", state="ONLINE"),
                           base("10.0.0.2", "3C:07:54:00:00:02", state="OFFLINE"),
                           base("10.0.0.3", "3C:07:54:00:00:03", state="ONLINE")],
                          bridge_hosts=[{"mac-address": "3C:07:54:00:00:03", "on-interface": "ether2"}], oui_table=OUI)
    topo = build_topology("GW", devs)
    assert topo["router"] == "GW"
    names = {p["name"]: p for p in topo["ports"]}
    assert set(names) == {"bridge", "ether2"}
    assert len(names["bridge"]["devices"]) == 2 and names["bridge"]["online"] == 1
    assert names["ether2"]["kind"] == "ethernet"


def test_topology_of_nothing_has_router_only():
    topo = build_topology(None, [])
    assert topo == {"router": "Роутер", "ports": []}


# --- події ---

def snap(*items):
    return enrich_devices(list(items), oui_table=OUI)


def test_first_snapshot_produces_no_events():
    assert diff_devices(None, snap(base(state="ONLINE"))) == []


def test_new_online_device_is_joined():
    ev = diff_devices(snap(), snap(base(state="ONLINE")))
    assert [e[0] for e in ev] == ["joined"] and "iPhone-Olga" in ev[0][2]


def test_new_offline_device_is_just_new():
    assert [e[0] for e in diff_devices(snap(), snap(base(state="OFFLINE")))] == ["new"]


def test_device_going_offline_and_back():
    on, off = snap(base(state="ONLINE")), snap(base(state="OFFLINE"))
    assert [e[0] for e in diff_devices(on, off)] == ["left"]
    assert [e[0] for e in diff_devices(off, on)] == ["online"]


def test_vanished_device_is_removed():
    assert [e[0] for e in diff_devices(snap(base()), snap())] == ["removed"]


def test_ip_change_and_port_move_are_reported():
    a = snap(base(ip="10.0.0.5", iface="ether2", state="ONLINE"))
    b = snap(base(ip="10.0.0.77", iface="wlan1", state="ONLINE"))
    kinds = [e[0] for e in diff_devices(a, b)]
    assert "ip" in kinds and "moved" in kinds


def test_no_changes_no_events():
    s = snap(base(state="ONLINE"))
    assert diff_devices(s, snap(base(state="ONLINE"))) == []


def test_unknown_port_dash_does_not_count_as_move():
    a = snap(base(iface="", state="ONLINE"))
    b = snap(base(iface="ether2", state="ONLINE"))
    assert "moved" not in [e[0] for e in diff_devices(a, b)]


# --- тексти для вікна ---

from netmodel import device_label, event_tag, format_device_details, format_topology_summary  # noqa: E402


def test_label_prefers_hostname_vendor_ip_and_truncates():
    assert device_label({"hostname": "iPhone", "ip": "1.1.1.1", "vendor": "Apple"}) == "iPhone"
    assert device_label({"hostname": "(без імені)", "ip": "1.1.1.1", "vendor": "Apple"}) == "Apple"
    assert device_label({"hostname": "(без імені)", "ip": "1.1.1.1", "vendor": "-"}) == "1.1.1.1"
    long = device_label({"hostname": "a" * 40, "ip": "1.1.1.1"})
    assert len(long) == 14 and long.endswith("…")


def test_summary_counts():
    text = format_topology_summary([{"state": "ONLINE"}, {"state": "OFFLINE"}, {"state": "ARP"}])
    assert "Пристроїв: 3" in text and "Онлайн: 1" in text and "Офлайн: 2" in text


def test_details_for_wired_device_has_no_wifi_block():
    d = enrich_devices([base(state="ONLINE")], oui_table=OUI)[0]
    text = format_device_details(d)
    assert "iPhone-Olga" in text and "Статус: ONLINE" in text and "Виробник: Apple" in text
    assert "Сигнал" not in text and "Оренда DHCP: 9m" in text


def test_details_for_wifi_device_shows_signal_and_rates():
    wifi = [{"mac-address": "3C:07:54:00:00:01", "interface": "wlan1", "signal": "-61", "tx-rate": "866Mbps", "rx-rate": "780Mbps"}]
    text = format_device_details(enrich_devices([base()], wifi_clients=wifi, oui_table=OUI)[0])
    assert "Порт: wlan1 (Wi-Fi)" in text and "Сигнал: -61 dBm" in text and "866Mbps / 780Mbps" in text


def test_details_explain_private_mac():
    d = enrich_devices([base(mac="DA:A1:19:00:00:01", host="(без імені)")], oui_table=OUI)[0]
    assert "MAC приватний" in format_device_details(d)


def test_details_do_not_crash_on_minimal_dict():
    assert "Статус: OFFLINE" in format_device_details({})


@pytest.mark.parametrize("kind,tag", [("joined", "good"), ("online", "good"), ("left", "bad"), ("removed", "bad"),
                                      ("moved", "warn"), ("ip", "warn"), ("new", "warn"), ("???", "warn")])
def test_event_tags(kind, tag):
    assert event_tag(kind) == tag
