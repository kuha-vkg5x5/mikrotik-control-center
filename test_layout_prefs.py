import layout_prefs as lp


def test_clamp_int():
    assert lp.clamp_int(100, 50, 600, 80) == 100
    assert lp.clamp_int(5, 50, 600, 80) == 50 and lp.clamp_int(9999, 50, 600, 80) == 600
    assert lp.clamp_int("120", 50, 600, 80) == 120 and lp.clamp_int(120.9, 50, 600, 80) == 120
    for bad in (None, "abc", True, [], float("inf"), float("nan")):
        assert lp.clamp_int(bad, 50, 600, 80) == 80


def test_max_log_height():
    assert lp.max_log_height(760) == 456 and lp.max_log_height(60) == lp.LOG_MIN and lp.max_log_height(5000) == lp.LOG_MAX


def test_parse_geometry():
    assert lp.parse_geometry("1280x760+10+20") == (1280, 760, 10, 20)
    assert lp.parse_geometry("1280x760") == (1280, 760, None, None)
    assert lp.parse_geometry("1280x760-5+7") == (1280, 760, -5, 7)
    for bad in ("", None, "abc", "12x7", "1280*760", "1280x760+1"):
        assert lp.parse_geometry(bad) is None


def test_fit_geometry():
    assert lp.fit_geometry(1280, 760, 10, 20, 1920, 1080) == "1280x760+10+20"
    assert lp.fit_geometry(5000, 5000, 0, 0, 1920, 1080) == "1920x1080+0+0"             # не більше за екран
    assert lp.fit_geometry(100, 100, 0, 0, 1920, 1080).startswith("900x560")             # не менше за мінімум
    g = lp.parse_geometry(lp.fit_geometry(1280, 760, 5000, 5000, 1920, 1080))            # позиція поза екраном
    assert g[2] < 1920 and g[3] < 1080
    g = lp.parse_geometry(lp.fit_geometry(1280, 760, -3000, -50, 1920, 1080))
    assert g[2] == 0 and g[3] == 0
    g = lp.parse_geometry(lp.fit_geometry(1280, 760, None, None, 1920, 1080))            # без позиції — по центру
    assert g[2] == 320


def test_valid_window():
    assert lp.valid_window("1280x760+0+0") == "1280x760+0+0"
    assert lp.valid_window("100x100") == "" and lp.valid_window("junk") == "" and lp.valid_window(None) == ""
    assert lp.valid_window("9999x9999") == ""


def test_clean_dialog_sizes():
    raw = {"a": [800, 600], "b": [10, 10], "c": "x", "d": [800], "e": [True, 600], 5: [800, 600], "f": [800.7, 600.2]}
    assert lp.clean_dialog_sizes(raw) == {"a": [800, 600], "f": [800, 600]}
    assert lp.clean_dialog_sizes(None) == {}
    many = {f"k{i}": [500, 500] for i in range(50)}
    assert len(lp.clean_dialog_sizes(many)) == lp.MAX_DIALOG_KEYS


def test_size_memory():
    saved = []
    m = lp.SizeMemory({}, lambda: saved.append(1))
    assert m.get("x", (700, 520)) == (700, 520)
    assert m.set("x", 900, 700) and m.get("x", (700, 520)) == (900, 700) and len(saved) == 1
    assert m.set("x", 900, 700) and len(saved) == 1                       # без змін — не зберігаємо знову
    assert not m.set("x", 50, 50) and m.get("x", (1, 1)) == (900, 700)    # крихітні розміри ігноруємо
    assert m.get("x", (700, 520), limit=(800, 600)) == (800, 600)         # не більше за екран
    assert m.get("none", (100, 100)) == (lp.DIALOG_MIN, lp.DIALOG_MIN)    # не менше за мінімум
    for i in range(40):
        m.set(f"k{i}", 500, 500)
    assert len(m.sizes) == lp.MAX_DIALOG_KEYS
    m.reset()
    assert m.sizes == {}
