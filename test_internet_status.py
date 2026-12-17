import json

import internet_status as inet


def test_parse_rtt():
    assert inet.parse_rtt("12ms345us") == 12.345
    assert inet.parse_rtt("5ms") == 5
    assert inet.parse_rtt("1s20ms") == 1020
    assert inet.parse_rtt(7) == 7
    assert inet.parse_rtt("") is None and inet.parse_rtt(None) is None and inet.parse_rtt("abc") is None


def test_summarize_ping():
    replies = [{"sent": "1", "received": "1", "time": "10ms"}, {"sent": "2", "received": "2", "time": "20ms"}]
    assert inet.summarize_ping(replies) == {"sent": 2, "received": 2, "avg_ms": 15.0}
    assert inet.summarize_ping([{"sent": "2", "received": "0"}]) == {"sent": 2, "received": 0, "avg_ms": None}
    assert inet.summarize_ping([]) == {"sent": 0, "received": 0, "avg_ms": None}
    assert inet.summarize_ping(None)["received"] == 0
    assert inet.summarize_ping(["junk"])["received"] == 0


def test_default_route_picks_active_and_skips_disabled():
    routes = [{"dst-address": "10.0.0.0/8", "active": True},
              {"dst-address": "0.0.0.0/0", "gateway": "A", "active": False},
              {"dst-address": "0.0.0.0/0", "gateway": "B", "active": True},
              {"dst-address": "0.0.0.0/0", "gateway": "C", "active": True, "disabled": True}]
    assert inet.default_route(routes)["gateway"] == "B"
    assert inet.default_route([{"dst-address": "0.0.0.0/0", "gateway": "A", "active": "false"}])["active"] is False
    assert inet.default_route([]) is None and inet.default_route(None) is None


def test_evaluate_online_and_reasons():
    ok = {"8.8.8.8": {"sent": 1, "received": 1, "avg_ms": 12.34}, "1.1.1.1": {"sent": 1, "received": 0, "avg_ms": None}}
    bad = {"8.8.8.8": {"sent": 1, "received": 0, "avg_ms": None}}
    route = [{"dst-address": "0.0.0.0/0", "gateway": "1.2.3.4", "active": True}]
    s = inet.evaluate(ok, route)
    assert s["online"] and s["ping_ms"] == 12.3 and s["gateway"] == "1.2.3.4" and s["reason"] == ""
    assert "ping" in inet.evaluate(bad, route)["reason"]
    assert "немає маршруту" in inet.evaluate(bad, [])["reason"]
    assert "неактивний" in inet.evaluate(bad, [{"dst-address": "0.0.0.0/0", "active": False}])["reason"]


def test_record_and_outages():
    st = {"last_ok": None, "events": []}
    st, ch = inet.record(st, True, 100)
    assert ch and st["last_ok"] == 100 and st["events"] == [{"t": 100, "up": True}]
    st, ch = inet.record(st, True, 110)
    assert not ch and st["last_ok"] == 110 and len(st["events"]) == 1
    st, ch = inet.record(st, False, 120)
    assert ch and st["last_ok"] == 110
    assert inet.outages(st["events"], 150) == [{"start": 120, "end": None, "seconds": 30}]
    st, ch = inet.record(st, True, 200)
    assert inet.outages(st["events"], 300) == [{"start": 120, "end": 200, "seconds": 80}]


def test_first_measurement_offline_has_no_last_ok():
    st, _ = inet.record({"last_ok": None, "events": []}, False, 50)
    assert st["last_ok"] is None
    assert inet.outages(st["events"], 80)[0]["seconds"] == 30


def test_event_limit():
    st = {"last_ok": None, "events": []}
    for i in range(inet.MAX_EVENTS + 50):
        st, _ = inet.record(st, i % 2 == 0, i)
    assert len(st["events"]) == inet.MAX_EVENTS


def test_period_summary():
    ev = [{"t": 0, "up": True}, {"t": 1000, "up": False}, {"t": 1100, "up": True},
          {"t": 5000, "up": False}, {"t": 5300, "up": True}]
    assert inet.period_summary(ev, 6000, window=86400) == {"count": 2, "seconds": 400}
    assert inet.period_summary(ev, 6000, window=1000) == {"count": 1, "seconds": 300}   # старий перепад поза вікном
    assert inet.period_summary(ev, 6000, window=800) == {"count": 1, "seconds": 100}
    assert inet.period_summary([], 10) == {"count": 0, "seconds": 0}


def test_period_summary_clips_ongoing_outage_to_window():
    ev = [{"t": 0, "up": False}]
    assert inet.period_summary(ev, 10000, window=1000) == {"count": 1, "seconds": 1000}


def test_format_duration():
    assert inet.format_duration(5) == "5 с"
    assert inet.format_duration(125) == "2 хв"
    assert inet.format_duration(3700) == "1 год 1 хв"
    assert inet.format_duration(90000) == "1 д 1 год"
    assert inet.format_duration(-5) == "0 с"


def test_status_lines():
    assert inet.status_lines(None, {}, 0)[0] == "Інтернет: невідомо"
    st = {"last_ok": 1000, "events": [{"t": 500, "up": False}, {"t": 1000, "up": True}]}
    main, extra = inet.status_lines({"online": True, "ping_ms": 12.0, "reason": ""}, st, 2000)
    assert "є" in main and "12.0 мс" in main and "зараз" in extra and "перепадів: 1" in extra
    off = {"online": False, "ping_ms": None, "reason": "нема маршруту"}
    main, extra = inet.status_lines(off, {"last_ok": None, "events": []}, 2000)
    assert "НЕМАЄ" in main and "нема маршруту" in main and "невідомо" in extra


def test_state_roundtrip_and_corrupt(tmp_path):
    p = str(tmp_path / "i.json")
    assert inet.load_state(p) == {"last_ok": None, "events": []}
    st = {"last_ok": 5, "events": [{"t": 1, "up": True}]}
    assert inet.save_state(p, st) and inet.load_state(p) == st
    (tmp_path / "bad.json").write_text("{oops")
    assert inet.load_state(str(tmp_path / "bad.json"))["events"] == []
    (tmp_path / "w.json").write_text(json.dumps({"events": [{"t": "x", "up": True}, 5, {"t": 1, "up": 1}], "last_ok": "z"}))
    assert inet.load_state(str(tmp_path / "w.json")) == {"last_ok": None, "events": []}
    (tmp_path / "l.json").write_text("[1,2]")
    assert inet.load_state(str(tmp_path / "l.json"))["events"] == []


def test_internet_path(tmp_path):
    assert inet.internet_path("My Router!", str(tmp_path)).endswith("internet_My_Router.json")
    assert inet.internet_path("", str(tmp_path)).endswith("internet_router.json")


def test_describe_replies():
    assert "жодної" in inet.describe_replies([])
    d = inet.describe_replies([{"host": "8.8.8.8", "time": "5ms", "sent": "1", "received": "1"}])
    assert "1 запис" in d and "отримано 1 з 1" in d and "host=8.8.8.8" in d
    assert len(inet.describe_replies([{"x": "y" * 500}])) <= 220
    assert "?" in inet.describe_replies([{"a": 1}])


def test_public_traffic():
    conns = [
        {"dst-address": "142.250.1.1:443", "repl-bytes": "5000", "protocol": "tcp"},
        {"dst-address": "10.0.0.9:80", "repl-bytes": "100"},                       # локальна адреса
        {"dst-address": "8.8.8.8:53", "repl-bytes": "0", "tcp-state": "syn-sent"},  # відповіді ще не було
        {"dst-address": "93.184.216.34:443", "tcp-state": "established"},
        {"dst-address": "1.1.1.1:443", "assured": "true"},
        {"dst-address": "169.254.1.1:80", "repl-bytes": "10"}, "junk", {"repl-bytes": "5"}]
    r = inet.public_traffic(conns)
    assert r == {"count": 3, "example": "142.250.1.1:443"}
    assert inet.public_traffic(None) == {"count": 0, "example": ""}
    assert inet.public_traffic([{"dst-address": "8.8.4.4", "repl-bytes": "x"}])["count"] == 0


def test_evaluate_uses_traffic_when_ping_blocked():
    lost = {"8.8.8.8": {"sent": 2, "received": 0, "avg_ms": None}}
    route = [{"dst-address": "0.0.0.0/0", "gateway": "1.2.3.4", "active": True}]
    s = inet.evaluate(lost, route, {"count": 4, "example": "x"})
    assert s["online"] and s["via"] == "traffic" and s["ping_ms"] is None
    assert not inet.evaluate(lost, route, {"count": 0, "example": ""})["online"]
    assert not inet.evaluate(lost, route, None)["online"]
    # без активного маршруту трафік не рахується
    assert not inet.evaluate(lost, [], {"count": 4, "example": "x"})["online"]
    ok = {"8.8.8.8": {"sent": 1, "received": 1, "avg_ms": 5.0}}
    assert inet.evaluate(ok, route, {"count": 9, "example": "x"})["via"] == "ping"


def test_status_text_for_traffic_mode():
    main, _ = inet.status_lines({"online": True, "via": "traffic", "ping_ms": None, "reason": ""}, {"events": []}, 1)
    assert "за трафіком" in main


def test_quality_levels_for_chart():
    base = {"online": True, "via": "ping", "ping_ms": 20.0, "loss": 0}
    assert inet.quality(base) == 2
    assert inet.quality({**base, "loss": 50}) == 1
    assert inet.quality({**base, "ping_ms": 400.0}) == 1
    assert inet.quality({**base, "via": "traffic", "ping_ms": None}) == 2
    assert inet.quality({"online": False}) == 0 and inet.quality(None) == 0


def test_evaluate_reports_loss():
    ok = {"8.8.8.8": {"sent": 2, "received": 1, "avg_ms": 30.0}}
    assert inet.evaluate(ok, [])["loss"] == 50


def test_chart_points_maps_levels():
    from internet_view import chart_points
    pts = chart_points([(0, 2), (50, 1), (100, 0)], 0, 100, 200, 10, 50)
    assert pts == [(0.0, 10, 2), (100.0, 30.0, 1), (200.0, 50, 0)]
