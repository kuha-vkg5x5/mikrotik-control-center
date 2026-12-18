import pytest

from topology_glyphs import GLYPHS
from topology_tree import layout_tree


def topo(*sizes):
    ports = []
    for i, n in enumerate(sizes):
        ports.append({"name": f"p{i}", "kind": "ethernet", "online": n,
                      "devices": [{"key": f"p{i}d{j}"} for j in range(n)]})
    return {"router": "GW", "ports": ports}


def widths(t):
    out = {"router": 120}
    for p in t["ports"]:
        out[f"port:{p['name']}"] = 110
        for d in p["devices"]:
            out[f"dev:{d['key']}"] = 150
    return out


def test_columns_go_left_to_right():
    t = topo(2, 1)
    out = layout_tree(t, 900, 400, widths(t))
    xr, xp, xd = out["nodes"]["router"][0], out["nodes"]["port:p0"][0], out["nodes"]["dev:p0d0"][0]
    assert xr < xp < xd


def test_every_node_and_edge_exists():
    t = topo(3, 2)
    out = layout_tree(t, 900, 400, widths(t))
    assert len(out["nodes"]) == 1 + 2 + 5 and len(out["edges"]) == 2 + 5
    assert all(a in out["nodes"] and b in out["nodes"] for a, b in out["edges"])


def test_port_is_centered_on_its_devices_and_router_on_ports():
    t = topo(3)
    out = layout_tree(t, 900, 400, widths(t))
    ys = [out["nodes"][f"dev:p0d{j}"][1] for j in range(3)]
    assert out["nodes"]["port:p0"][1] == pytest.approx((ys[0] + ys[-1]) / 2)
    assert out["nodes"]["router"][1] == pytest.approx(out["nodes"]["port:p0"][1])


def test_collapsed_port_hides_children():
    t = topo(3, 2)
    out = layout_tree(t, 900, 400, widths(t), collapsed={"port:p0"})
    assert "dev:p0d0" not in out["nodes"] and "dev:p1d0" in out["nodes"]
    assert "port:p0" not in out["groups"] and "port:p1" in out["groups"]


def test_empty_topology_has_only_router_in_the_middle():
    out = layout_tree(topo(), 600, 300, {"router": 120})
    assert list(out["nodes"]) == ["router"] and out["nodes"]["router"][1] == pytest.approx(150)


def test_tall_content_scrolls_and_clamps():
    t = topo(30)
    out = layout_tree(t, 900, 300, widths(t), scroll=10 ** 6)
    assert out["content_h"] > 300 and out["scroll"] == int(out["content_h"] - 300)
    assert layout_tree(t, 900, 300, widths(t), scroll=-5)["scroll"] == 0


def test_glyph_names_cover_icon_kinds():
    from topology_icons import KINDS
    assert set(KINDS) <= set(GLYPHS)
