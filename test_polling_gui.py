"""Перевірка економного опитування: прихована вкладка опитується рідше, перехід на вкладку будить цикл."""
import os
import tempfile
import threading
import time
import tkinter as tk

import pytest


@pytest.fixture(scope="module")
def app():
    try:
        probe = tk.Tk()
        probe.destroy()
    except tk.TclError:
        pytest.skip("немає дисплея")
    os.environ["MTCC_DATA_DIR"] = tempfile.mkdtemp()
    import app_gui
    a = app_gui.FullMikroTikApp()
    a.withdraw()
    yield a
    a.destroy()


def pump(app, seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.update()
        time.sleep(0.02)


def test_interval_is_slower_for_hidden_tab(app):
    assert app._interval(3, True) == 3
    assert app._interval(3, False) == 3 * app.BACKGROUND_SLOWDOWN


def test_nap_wakes_on_tab_change(app):
    app.is_connected = True
    started = time.time()
    t = threading.Thread(target=lambda: app._nap(10))
    t.start()
    time.sleep(0.3)
    app.tabs.set("Пристрої" if False else "Підключені пристрої")
    t.join(3)
    assert not t.is_alive() and time.time() - started < 3


def test_topology_loop_polls_only_fast_when_tab_is_open(app):
    app.is_connected = True
    calls = []
    app._fetch_topology = lambda: calls.append(1)                    # лише рахуємо запити, без звернення до tk із потоку
    app._interval = lambda base, visible: 0.1 if visible else 30      # пришвидшуємо тест
    app.tabs.set("Моніторинг")                                        # топологія прихована
    app.topo_live_active = True
    t = threading.Thread(target=app._topology_loop, daemon=True)
    t.start()
    pump(app, 1.0)
    hidden_calls = len(calls)
    assert hidden_calls <= 2                                          # лише стартовий запит
    app.tabs.set("Топологія")                                         # відкрили вкладку -> цикл прокинувся
    pump(app, 1.0)
    assert len(calls) - hidden_calls >= 5
    app.topo_live_active = False
    app.is_connected = False
    t.join(3)
    assert not t.is_alive()


def test_charts_are_not_redrawn_while_hidden(app):
    drawn = []
    app._redraw_charts = lambda: drawn.append(1)
    app.samples.clear()
    app.tabs.set("Топологія")
    app._on_monitor_data({"cpu": 5, "ram": 10, "rx_mbps": 1, "tx_mbps": 1})
    assert drawn == [] and len(app.samples) == 1                     # точка збережена, малювання пропущено
    app.tabs.set("Моніторинг")                                        # повернулися -> домальовуємо один раз
    assert drawn == [1]
