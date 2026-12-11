import tkinter as tk

import pytest

from topology_icons import KINDS, draw_node_icon, icon_kind_for_device, icon_kind_for_port


def test_device_and_port_mapping():
    assert icon_kind_for_device({"type": "phone"}) == "phone"
    assert icon_kind_for_device({"type": "network"}) == "network"
    assert icon_kind_for_device({"type": "щось нове"}) == "unknown"
    assert icon_kind_for_device(None) == "unknown"
    assert icon_kind_for_port("wifi") == "wifi"
    assert icon_kind_for_port("ethernet") == "switch" and icon_kind_for_port("other") == "switch"


@pytest.fixture(scope="module")
def canvas():
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("немає дисплея")
    root.withdraw()
    cv = tk.Canvas(root, width=200, height=200)
    yield cv
    root.destroy()


@pytest.mark.parametrize("kind", list(KINDS) + ["server", "нема-такого"])
@pytest.mark.parametrize("dim", [False, True])
def test_every_icon_draws_inside_its_box(canvas, kind, dim):
    canvas.delete("all")
    draw_node_icon(canvas, kind, 100, 100, 24, "#101018", dim=dim, tag="t")
    items = canvas.find_withtag("t")
    assert items
    x1, y1, x2, y2 = canvas.bbox("t")
    assert x1 >= 100 - 24 - 6 and x2 <= 100 + 24 + 6 and y1 >= 100 - 24 - 6 and y2 <= 100 + 24 + 6
