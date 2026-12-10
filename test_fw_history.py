from fw_history import add_sample, clear_history, history_path, load_history, save_history, should_store


def test_path_sanitized(tmp_path):
    p = history_path("My Router/1:х", str(tmp_path))
    assert p.endswith("fw_history_My_Router_1.json") or "fw_history_" in p
    assert "/" not in p.split("fw_history_")[1] and ":" not in p.split("fw_history_")[1]
    assert history_path("", ".").endswith("fw_history_router.json")


def test_save_load_roundtrip(tmp_path):
    p = str(tmp_path / "h.json")
    assert save_history(p, [{"t": 1.0, "total": 5}])
    assert load_history(p) == [{"t": 1.0, "total": 5}]


def test_load_missing_or_corrupt(tmp_path):
    assert load_history(str(tmp_path / "nope.json")) == []
    p = tmp_path / "bad.json"
    p.write_text("{oops", encoding="utf-8")
    assert load_history(str(p)) == []
    p.write_text('{"samples": [1, {"t": "x"}, {"t": 5}]}', encoding="utf-8")
    assert load_history(str(p)) == [{"t": 5}]
    p.write_text("[1,2]", encoding="utf-8")
    assert load_history(str(p)) == []


def test_save_failure_returns_false(tmp_path):
    assert save_history(str(tmp_path / "no_such_dir" / "h.json"), []) is False


def test_should_store():
    assert should_store([], 100)
    assert not should_store([{"t": 100}], 120)
    assert should_store([{"t": 100}], 130)


def test_add_sample_trims_age_and_count():
    old = [{"t": 0}, {"t": 900}]
    res = add_sample(old, {"t": 1000}, max_age=500)
    assert [s["t"] for s in res] == [900, 1000]
    assert old == [{"t": 0}, {"t": 900}]
    res = add_sample([{"t": i} for i in range(10)], {"t": 10}, max_points=3)
    assert [s["t"] for s in res] == [8, 9, 10]


def test_clear(tmp_path):
    p = str(tmp_path / "h.json")
    save_history(p, [])
    assert clear_history(p) and clear_history(p)
