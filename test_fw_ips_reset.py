from fw_analytics import count_new_offenders, offender_keys, summarize_address_lists
from fw_history import baseline_path, load_baseline, save_baseline


def _lists(*pairs):
    return summarize_address_lists([{"list": l, "address": a, "dynamic": "true"} for l, a in pairs])


def test_new_offenders_counted_from_reset():
    before = _lists(("scan", "1.1.1.1"), ("scan", "2.2.2.2"))
    base = offender_keys(before)
    assert count_new_offenders(before, base) == 0
    after = _lists(("scan", "1.1.1.1"), ("scan", "2.2.2.2"), ("brute", "3.3.3.3"))
    assert count_new_offenders(after, base) == 1


def test_baseline_roundtrip(tmp_path):
    p = baseline_path("Firewall PC", str(tmp_path))
    assert "fw_ips_baseline_" in p
    assert load_baseline(p) is None
    assert save_baseline(p, {"a|1", "b|2"})
    assert load_baseline(p) == {"a|1", "b|2"}


def test_reset_all_tables_continues_on_error():
    from core_mikrotik import MikroTikManager
    mt = MikroTikManager.__new__(MikroTikManager)
    calls = []

    def fake(table):
        calls.append(table)
        if table == "mangle":
            raise RuntimeError("no such")
    mt.reset_firewall_counters = fake
    done, failed = mt.reset_all_firewall_counters()
    assert calls == ["filter", "nat", "mangle", "raw"]
    assert done == ["filter", "nat", "raw"] and "mangle" in failed
