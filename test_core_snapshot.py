"""Перевіряє MikroTikManager.get_network_snapshot і get_connected_devices на підробному роутері."""
from core_mikrotik import MikroTikManager


class FakeApi:
    def __init__(self, tables):
        self.tables = tables

    def path(self, *parts):
        data = self.tables[parts]          # відсутня таблиця -> KeyError, як «немає команди» на роутері
        if isinstance(data, Exception):
            raise data
        return iter(data)


def make(tables):
    mt = MikroTikManager()
    mt.api = FakeApi(tables)
    return mt


LEASES = [{"address": "10.0.0.5", "active-mac-address": "3C:07:54:00:00:01", "status": "bound", "host-name": "iPhone-Olga"},
          {"address": "10.0.0.6", "active-mac-address": "4C:5E:0C:00:00:02", "status": "bound"}]
BASE = {("ip", "dhcp-server", "lease"): LEASES, ("ip", "arp"): [], ("system", "identity"): [{"name": "GW"}]}


def test_connected_devices_still_works():
    devs = make(BASE).get_connected_devices()
    assert [d["ip"] for d in devs] == ["10.0.0.5", "10.0.0.6"]


def test_snapshot_works_without_bridge_and_wifi_tables():
    snap = make(BASE).get_network_snapshot()
    assert snap["router_name"] == "GW"
    d = snap["devices"][0]
    assert d["type"] == "phone" and d["vendor"] == "Apple" and d["port"] == "-"


def test_snapshot_uses_bridge_hosts_for_ports():
    tables = {**BASE, ("interface", "bridge", "host"): [{"mac-address": "3C:07:54:00:00:01", "on-interface": "ether4"}]}
    assert make(tables).get_network_snapshot()["devices"][0]["port"] == "ether4"


def test_snapshot_reads_new_style_wifi_table():
    tables = {**BASE, ("interface", "wifi", "registration-table"): [
        {"mac-address": "3C:07:54:00:00:01", "interface": "wifi1", "signal": "-55"}]}
    d = make(tables).get_network_snapshot()["devices"][0]
    assert (d["port"], d["signal"]) == ("wifi1", "-55 dBm")


def test_snapshot_falls_back_to_old_wireless_table():
    tables = {**BASE, ("interface", "wifi", "registration-table"): RuntimeError("no such command"),
              ("interface", "wireless", "registration-table"): [
                  {"mac-address": "3C:07:54:00:00:01", "interface": "wlan1", "signal-strength": "-60@2GHz"}]}
    d = make(tables).get_network_snapshot()["devices"][0]
    assert (d["port"], d["signal"]) == ("wlan1", "-60@2GHz")


def test_snapshot_without_identity_uses_default_name():
    tables = {("ip", "dhcp-server", "lease"): [], ("ip", "arp"): []}
    snap = make(tables).get_network_snapshot()
    assert snap["router_name"] == "Роутер" and snap["devices"] == []


def test_tunnels_snapshot_with_missing_tables():
    # на RouterOS без WireGuard/L2TP/EoIP таблиць немає: програма не падає
    assert make({}).get_tunnels_snapshot() == []


def test_tunnels_snapshot_collects_all_protocols():
    tables = {("interface", "wireguard", "peers"): [{"interface": "wg0", "public-key": "K" * 10, "last-handshake": "5s"}],
              ("ppp", "active"): [{"name": "u1", "service": "l2tp", "caller-id": "1.1.1.1", "uptime": "1m"}],
              ("interface", "l2tp-client"): [],
              ("interface", "eoip"): [{"name": "eoip1", "running": True}]}
    rows = make(tables).get_tunnels_snapshot()
    assert [r["proto"] for r in rows] == ["WireGuard", "L2TP", "EoIP"]


def test_firewall_analytics_missing_tables():
    data = make({}).get_firewall_analytics()
    assert data == {"router_name": "router", "rules": [], "address_list": []}


def test_firewall_analytics_merges_filter_and_raw():
    tables = {("ip", "firewall", "filter"): [{"chain": "input"}], ("ip", "firewall", "raw"): [{"chain": "prerouting"}],
              ("ip", "firewall", "address-list"): [{"list": "x"}], ("system", "identity"): [{"name": "GW"}]}
    data = make(tables).get_firewall_analytics()
    assert [r["chain"] for r in data["rules"]] == ["input", "prerouting"] and data["router_name"] == "GW"
