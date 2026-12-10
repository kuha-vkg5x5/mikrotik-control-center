import pytest

from tunnels import (DISABLED, OFFLINE, ONLINE, build_tunnel_rows, count_states, diff_tunnels, eoip_rows,
                     filter_rows, format_bytes, format_duration, l2tp_rows, parse_duration, row_tag, row_text,
                     wireguard_rows)


@pytest.mark.parametrize("text,sec", [("1m23s", 83), ("2d3h", 183600), ("1w", 604800), ("00:01:23", 83), ("45s", 45),
                                      ("never", None), ("", None), (None, None), ("abc", None), ("1x", None)])
def test_parse_duration(text, sec):
    assert parse_duration(text) == sec


def test_format_duration():
    assert format_duration(None) == "-"
    assert format_duration(0) == "0s"
    assert format_duration(90061) == "1d 1h"
    assert format_duration(75) == "1m 15s"


@pytest.mark.parametrize("v,exp", [(0, "0 B"), (1023, "1023 B"), (2048, "2.0 KB"), (5 * 1024 ** 3, "5.0 GB"),
                                   ("1048576", "1.0 MB"), (None, "-"), ("x", "-"), (-5, "-")])
def test_format_bytes(v, exp):
    assert format_bytes(v) == exp


def peer(**kw):
    base = {"interface": "wg0", "public-key": "ABCDEFGHIJKLMNOP", "allowed-address": "10.9.0.2/32"}
    return {**base, **kw}


def test_wireguard_recent_handshake_is_online():
    r = wireguard_rows([peer(**{"last-handshake": "1m10s", "current-endpoint-address": "1.2.3.4",
                                "current-endpoint-port": "51820", "rx": "2048", "tx": "1024"}), ])[0]
    assert r["state"] == ONLINE and r["remote"] == "1.2.3.4:51820" and r["name"] == "ABCDEFGH…"


def test_wireguard_old_or_no_handshake_is_offline():
    assert wireguard_rows([peer(**{"last-handshake": "5m"})])[0]["state"] == OFFLINE
    r = wireguard_rows([peer()])[0]
    assert r["state"] == OFFLINE and "ніколи" in r["since"]


def test_wireguard_disabled_and_comment_name():
    r = wireguard_rows([peer(comment="Phone-Olga", disabled=True, **{"last-handshake": "5s"})])[0]
    assert r["state"] == DISABLED and r["name"] == "Phone-Olga"
    assert wireguard_rows([peer(disabled="true")])[0]["state"] == DISABLED


def test_wireguard_boundary_180s():
    assert wireguard_rows([peer(**{"last-handshake": "3m"})])[0]["state"] == ONLINE
    assert wireguard_rows([peer(**{"last-handshake": "3m1s"})])[0]["state"] == OFFLINE


def test_l2tp_only_l2tp_sessions_and_clients():
    active = [{"name": "ivan", "service": "l2tp", "caller-id": "5.5.5.5", "address": "10.8.0.5", "uptime": "1h2m"},
              {"name": "pptp-user", "service": "pptp", "caller-id": "6.6.6.6"}]
    clients = [{"name": "l2tp-out1", "connect-to": "vpn.example.com", "user": "me", "running": True},
               {"name": "l2tp-out2", "connect-to": "x", "running": False},
               {"name": "l2tp-out3", "connect-to": "y", "disabled": True}]
    rows = l2tp_rows(active, clients)
    assert [r["name"] for r in rows] == ["ivan", "l2tp-out1", "l2tp-out2", "l2tp-out3"]
    assert [r["state"] for r in rows] == [ONLINE, ONLINE, OFFLINE, DISABLED]
    assert rows[0]["since"] == "аптайм 1h 2m"


def test_eoip_states():
    rows = eoip_rows([{"name": "eoip1", "remote-address": "9.9.9.9", "tunnel-id": "10", "running": "true"},
                      {"name": "eoip2", "remote-address": "8.8.8.8", "running": "false"},
                      {"name": "eoip3", "disabled": "true"}])
    assert [r["state"] for r in rows] == [ONLINE, OFFLINE, DISABLED]
    assert rows[0]["inner"] == "id 10" and rows[1]["inner"] == "-"


def test_build_filter_count_empty():
    assert build_tunnel_rows([], [], [], []) == []
    rows = build_tunnel_rows([peer(**{"last-handshake": "1s"})], [], [], [{"name": "e", "running": False}])
    assert [r["proto"] for r in rows] == ["WireGuard", "EoIP"]
    assert len(filter_rows(rows, "EoIP")) == 1 and len(filter_rows(rows, "Всі")) == 2
    assert count_states(rows) == {"total": 2, "online": 1, "offline": 1}
    assert count_states([]) == {"total": 0, "online": 0, "offline": 0}


def test_row_tag_and_text():
    rows = build_tunnel_rows([peer(**{"last-handshake": "1s", "rx": 100, "tx": 200})], [], [], [])
    assert row_tag(rows[0]) == "online"
    assert "100 B / 200 B" in row_text(rows[0])
    assert row_tag({"state": DISABLED}) == "disabled" and row_tag({"state": OFFLINE}) == "offline"


def test_row_with_missing_fields_does_not_crash():
    for rows in (wireguard_rows([{}]), l2tp_rows([{"service": "l2tp"}], [{}]), eoip_rows([{}])):
        assert all(row_text(r) for r in rows)


def test_diff_tunnels():
    old = build_tunnel_rows([peer(comment="A", **{"last-handshake": "1s"})], [], [], [{"name": "e", "running": True}])
    new = build_tunnel_rows([peer(comment="A", **{"last-handshake": "9m"})], [], [{"name": "c", "running": True}], [])
    kinds = [k for k, _ in diff_tunnels(old, new)]
    assert sorted(kinds) == ["bad", "bad", "good"]
    assert diff_tunnels(None, new) == []
    assert diff_tunnels(new, new) == []
