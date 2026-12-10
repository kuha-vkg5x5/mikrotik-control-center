import datetime
import json
import time

import traffic_usage as tu


def ts(y, mo, d, h=12, mi=0):
    return time.mktime(datetime.datetime(y, mo, d, h, mi).timetuple())


def test_first_sample_is_baseline_only():
    st = tu.new_iface()
    assert tu.add_sample(st, 1000, 2000, ts(2026, 12, 10)) == (0, 0)
    assert st["hours"] == {} and st["days"] == {}
    assert tu.counter_totals(st, ts(2026, 12, 10))["day"] == (0, 0)


def test_deltas_accumulate_in_hour_day_and_counters():
    st = tu.new_iface()
    t = ts(2026, 12, 10, 12, 0)
    tu.add_sample(st, 1000, 5000, t)
    assert tu.add_sample(st, 3 * tu.MIB + 1000, 5000 + tu.MIB, t + 60) == (3 * tu.MIB, tu.MIB)
    assert tu.add_sample(st, 4 * tu.MIB + 1000, 5000 + tu.MIB, t + 120) == (tu.MIB, 0)
    assert st["hours"][tu.hour_key(t)] == [4 * tu.MIB, tu.MIB]
    assert st["days"]["2026-12-10"] == [4 * tu.MIB, tu.MIB]
    assert tu.counter_totals(st, t + 120) == {k: (4 * tu.MIB, tu.MIB) for k in tu.KINDS}


def test_counter_reset_after_router_reboot_counts_from_zero():
    st = tu.new_iface()
    t = ts(2026, 12, 10)
    tu.add_sample(st, 10_000_000, 10_000_000, t)
    assert tu.add_sample(st, 500, 700, t + 30) == (500, 700)
    assert tu.add_sample(st, 1500, 700, t + 60) == (1000, 0)


def test_negative_or_garbage_values_are_safe():
    st = tu.new_iface()
    tu.add_sample(st, -5, "7", ts(2026, 12, 10))
    assert st["last"] == {"rx": 0, "tx": 7, "t": ts(2026, 12, 10)}


def test_manual_reset_only_touches_counter():
    st = tu.new_iface()
    t = ts(2026, 12, 10)
    tu.add_sample(st, 0, 0, t)
    tu.add_sample(st, 5 * tu.MIB, 0, t + 10)
    tu.reset_counter(st, "day", t + 20)
    tot = tu.counter_totals(st, t + 20)
    assert tot["day"] == (0, 0) and tot["week"] == (5 * tu.MIB, 0) and tot["year"] == (5 * tu.MIB, 0)
    assert st["days"]["2026-12-10"] == [5 * tu.MIB, 0]               # історія лишилась
    tu.add_sample(st, 6 * tu.MIB, 0, t + 30)
    assert tu.counter_totals(st, t + 30)["day"] == (tu.MIB, 0)
    try:
        tu.reset_counter(st, "century", t)
        assert False
    except ValueError:
        pass


def test_counters_roll_over_automatically_at_period_change():
    st = tu.new_iface()
    t = ts(2026, 12, 31, 23, 0)                    # четвер
    tu.add_sample(st, 0, 0, t)
    tu.add_sample(st, tu.MIB, 0, t + 60)
    nxt = ts(2027, 1, 1, 0, 30)                    # новий день, місяць і рік; тиждень 2026-W53 -> 2026-W53 (п'ятниця)
    tot = tu.counter_totals(st, nxt)
    assert tot["day"] == (0, 0) and tot["month"] == (0, 0) and tot["year"] == (0, 0)
    assert tot["week"] == (tu.MIB, 0)              # той самий ISO-тиждень
    tu.add_sample(st, 3 * tu.MIB, 0, nxt)
    assert tu.counter_totals(st, nxt)["day"] == (2 * tu.MIB, 0)


def test_period_keys():
    assert tu.period_key("day", ts(2026, 12, 10)) == "2026-12-10"
    assert tu.period_key("week", ts(2026, 12, 10)) == "2026-W50"
    assert tu.period_key("week", ts(2027, 1, 1)) == "2026-W53"
    assert tu.period_key("month", ts(2026, 3, 5)) == "2026-03"
    assert tu.period_key("year", ts(2026, 3, 5)) == "2026"


def test_buckets_day_week_month_year():
    st = tu.new_iface()
    now = ts(2026, 12, 10, 15, 30)
    st["hours"][tu.hour_key(now)] = [7, 8]
    st["hours"][tu.hour_key(now - 3600)] = [1, 2]
    day = tu.buckets(st, "День", now)
    assert len(day) == 24 and day[-1] == {"label": "15", "rx": 7, "tx": 8} and day[-2]["rx"] == 1
    st["days"]["2026-12-10"], st["days"]["2026-12-04"], st["days"]["2026-12-03"] = [10, 1], [5, 5], [99, 99]
    week = tu.buckets(st, "Тиждень", now)
    assert len(week) == 7 and week[-1]["rx"] == 10 and week[0]["rx"] == 5 and week[1]["rx"] == 0   # 03.12 не входить, 04.12 — перший
    assert week[-1]["label"] == "Чт\n10.12"
    month = tu.buckets(st, "Місяць", now)
    assert len(month) == 30 and month[-1]["label"] == "10" and sum(b["rx"] for b in month) == 10 + 5 + 99
    st["days"]["2026-11-20"], st["days"]["2025-12-31"], st["days"]["2025-11-30"] = [20, 2], [4, 4], [999, 999]
    year = tu.buckets(st, "Рік", now)
    assert len(year) == 12 and year[-1]["label"] == "Гру" and year[0]["label"] == "Січ"
    assert year[-1]["rx"] == 10 + 5 + 99 and year[-2]["rx"] == 20
    assert year[0]["rx"] == 0 and sum(b["rx"] for b in year) == 10 + 5 + 99 + 20      # грудень-2025 і раніше поза вікном
    try:
        tu.buckets(st, "Століття", now)
        assert False
    except ValueError:
        pass


def test_year_window_crosses_year_boundary():
    st = tu.new_iface()
    now = ts(2026, 2, 15)
    st["days"]["2025-03-10"], st["days"]["2025-02-28"] = [1, 1], [50, 50]
    year = tu.buckets(st, "Рік", now)
    assert [b["label"] for b in year][0] == "Бер" and year[0]["rx"] == 1 and year[-1]["label"] == "Лют"


def test_prune_old_data():
    st = tu.new_iface()
    now = ts(2026, 12, 10)
    st["hours"]["2026-12-01 10"] = [1, 1]
    st["days"]["2025-01-01"] = [1, 1]
    st["days"]["2026-01-01"] = [1, 1]
    tu.add_sample(st, 0, 0, now)
    assert "2026-12-01 10" not in st["hours"] and "2025-01-01" not in st["days"] and "2026-01-01" in st["days"]


def test_clear_history_keeps_baseline_and_counters():
    st = tu.new_iface()
    t = ts(2026, 12, 10)
    tu.add_sample(st, 0, 0, t)
    tu.add_sample(st, tu.MIB, 0, t + 5)
    tu.clear_history(st)
    assert st["hours"] == {} and st["days"] == {} and st["last"]["rx"] == tu.MIB
    assert tu.counter_totals(st, t + 5)["day"] == (tu.MIB, 0)


def test_totals_and_formats():
    items = [{"label": "a", "rx": 10, "tx": 5}, {"label": "b", "rx": 1, "tx": 0}]
    assert tu.totals(items) == (11, 5) and tu.totals([]) == (0, 0)
    assert tu.format_mb(0) == "0,0 МБ" and tu.format_mb(int(12.34 * tu.MIB)) == "12,3 МБ"
    assert tu.format_mb(1234 * tu.MIB) == "1 234 МБ"
    assert tu.format_size(500 * tu.MIB) == "500 МБ" and tu.format_size(2048 * tu.MIB) == "2 048 МБ (2,0 ГБ)"
    assert tu.card_value(int(5.55 * tu.MIB)) == "5,5" or tu.card_value(int(5.55 * tu.MIB)) == "5,6"
    assert tu.card_value(150 * tu.MIB) == "150"
    assert tu.axis_unit(100 * tu.MIB) == ("МБ", tu.MIB) and tu.axis_unit(5 * tu.GIB) == ("ГБ", tu.GIB)


def test_persistence_roundtrip_and_corrupt(tmp_path):
    p = str(tmp_path / "t.json")
    assert tu.load_usage(p) == {"ifaces": {}}
    usage = {"ifaces": {}}
    st = tu.iface_state(usage, "ether1")
    t = ts(2026, 12, 10)
    tu.add_sample(st, 0, 0, t)
    tu.add_sample(st, tu.MIB, 2 * tu.MIB, t + 60)
    assert tu.save_usage(p, usage)
    assert tu.load_usage(p) == usage
    (tmp_path / "bad.json").write_text("{oops")
    assert tu.load_usage(str(tmp_path / "bad.json")) == {"ifaces": {}}
    (tmp_path / "w.json").write_text(json.dumps({"ifaces": {"e": {"last": "x", "hours": {"a": [1]}, "days": {"2026-01-01": [1, "z"], "ok": [3, 4]},
                                                                  "counters": {"day": {"key": 1}, "week": "?"}}, "f": 5}}))
    r = tu.load_usage(str(tmp_path / "w.json"))
    assert r["ifaces"]["e"]["days"] == {"ok": [3, 4]} and r["ifaces"]["e"]["last"] is None
    assert r["ifaces"]["e"]["counters"] == {} and r["ifaces"]["f"] == tu.new_iface()
    (tmp_path / "l.json").write_text("[1]")
    assert tu.load_usage(str(tmp_path / "l.json")) == {"ifaces": {}}


def test_usage_path(tmp_path):
    assert tu.usage_path("My Router!", str(tmp_path)).endswith("traffic_My_Router.json")
    assert tu.usage_path("", str(tmp_path)).endswith("traffic_router.json")
