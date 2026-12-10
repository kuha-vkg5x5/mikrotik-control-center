import ping_tool as pt


def test_extract_ip():
    assert pt.extract_ip("● ONLINE | 10.0.0.5 | 3C:07") == "10.0.0.5"
    assert pt.extract_ip("no ip") is None and pt.extract_ip(None) is None
    assert pt.extract_ip("300.1.1.1 then 8.8.4.4") == "8.8.4.4"
    assert pt.extract_ip("1.2.3.4.5") is None


def test_normalize_host():
    assert pt.normalize_host("1.2.3.4:51820") == "1.2.3.4"
    assert pt.normalize_host("10.0.0.2/32") == "10.0.0.2"
    assert pt.normalize_host(" vpn.example.com ") == "vpn.example.com"
    assert pt.normalize_host("vpn.example.com:1701") == "vpn.example.com"
    for bad in ("", "-", None, "999.1.1.1", "bad host", "a;b", "12345", "x" * 300):
        assert pt.normalize_host(bad) is None, bad


def test_device_target_and_list():
    line = "● ONLINE   | 10.0.0.5        | 3C:07:54:00:00:01   | iPhone-Olga                | bridge         | 00:10:00"
    assert pt.device_target(line) == {"host": "10.0.0.5", "label": "iPhone-Olga", "online": True}
    off = "● OFFLINE  | 10.0.0.6        | 3C:07:54:00:00:02   |                            | bridge         | -"
    t = pt.device_target(off)
    assert t["label"] == "10.0.0.6" and not t["online"]
    assert pt.device_target("● ONLINE | | MAC") is None
    rows = [("online", line[2:]), ("offline", off[2:]), ("online", line[2:])]
    assert [d["host"] for d in pt.device_targets(rows)] == ["10.0.0.5"]            # без офлайн і дублів
    assert [d["host"] for d in pt.device_targets(rows, only_online=False)] == ["10.0.0.5", "10.0.0.6"]


def test_tunnel_targets():
    wg = {"name": "Phone", "inner": "10.8.0.2/32,192.168.9.0/24", "remote": "5.6.7.8:51820"}
    assert [t["host"] for t in pt.tunnel_targets(wg)] == ["10.8.0.2", "5.6.7.8"]
    subnet = {"name": "Site", "inner": "192.168.9.0/24", "remote": "5.6.7.8:51820"}
    assert [t["host"] for t in pt.tunnel_targets(subnet)] == ["5.6.7.8"]
    l2tp_cli = {"name": "to-hq", "inner": "vpnuser", "remote": "vpn.example.com"}
    assert [t["host"] for t in pt.tunnel_targets(l2tp_cli)] == ["vpn.example.com"]
    srv = {"name": "bob", "inner": "10.9.0.10", "remote": "10.9.0.10"}
    assert len(pt.tunnel_targets(srv)) == 1                                           # без дубля
    assert pt.tunnel_targets({"name": "x", "inner": "-", "remote": "-"}) == []


def test_tunnel_targets_all():
    rows = [{"name": "A", "state": "ONLINE", "inner": "10.8.0.2/32", "remote": "-"},
            {"name": "B", "state": "OFFLINE", "inner": "10.8.0.3/32", "remote": "-"},
            {"name": "C", "state": "ONLINE", "inner": "10.8.0.2/32", "remote": "-"},
            {"name": "D", "state": "ONLINE", "inner": "-", "remote": "-"}]
    assert pt.tunnel_targets_all(rows) == [{"host": "10.8.0.2", "label": "A"}]
    assert [t["label"] for t in pt.tunnel_targets_all(rows, only_online=False)] == ["A", "B"]


def test_bulk_limit():
    rows = [{"name": f"n{i}", "state": "ONLINE", "inner": f"10.0.{i // 250}.{i % 250 + 1}", "remote": ""} for i in range(100)]
    assert len(pt.tunnel_targets_all(rows)) == pt.MAX_BULK


def test_parse_ping_ok_partial_lost_error():
    ok = [{"seq": "0", "time": "3ms", "sent": "1", "received": "1"},
          {"seq": "1", "time": "5ms", "sent": "2", "received": "2", "min-rtt": "3ms", "avg-rtt": "4ms", "max-rtt": "5ms"}]
    r = pt.parse_ping_result(ok)
    assert (r["status"], r["sent"], r["received"], r["loss"], r["min"], r["avg"], r["max"]) == ("ok", 2, 2, 0, 3, 4, 5)
    part = [{"sent": "4", "received": "3", "time": "10ms"}]
    r = pt.parse_ping_result(part)
    assert r["status"] == "partial" and r["loss"] == 25 and r["avg"] == 10
    lost = [{"sent": "4", "received": "0", "status": "timeout"}]
    r = pt.parse_ping_result(lost)
    assert r["status"] == "lost" and r["loss"] == 100 and r["note"] == "timeout" and r["avg"] is None
    r = pt.parse_ping_result(None, error="no such host")
    assert r["status"] == "error" and r["note"] == "no such host"
    assert pt.parse_ping_result([])["status"] == "lost"
    assert pt.parse_ping_result(["junk"])["status"] == "lost"


def test_format_result():
    t = {"host": "10.0.0.5", "label": "iPhone"}
    tag, text = pt.format_result(t, pt.parse_ping_result([{"sent": "2", "received": "2", "time": "4ms"}]))
    assert tag == "good" and "iPhone (10.0.0.5)" in text and "2/2" in text and "4/4/4" in text
    tag, text = pt.format_result({"host": "1.1.1.1", "label": "1.1.1.1"}, pt.parse_ping_result([{"sent": "2", "received": "0", "status": "timeout"}]))
    assert tag == "bad" and "timeout" in text and text.startswith("1.1.1.1\n")
    tag, text = pt.format_result(t, pt.parse_ping_result(None, error="boom"))
    assert tag == "bad" and "помилка: boom" in text
    assert pt.format_result(t, pt.parse_ping_result([{"sent": "4", "received": "3", "time": "1ms"}]))[0] == "warn"
