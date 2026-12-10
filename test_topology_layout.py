import pytest

from topology_layout import layout_topology, node_radius


def topo(*port_sizes):
    ports = []
    for i, n in enumerate(port_sizes):
        ports.append({"name": f"p{i}", "kind": "ethernet", "online": n,
                      "devices": [{"key": f"p{i}d{j}"} for j in range(n)]})
    return {"router": "GW", "ports": ports}


def test_no_ports_gives_router_in_the_center():
    out = layout_topology(topo(), 600, 300)
    assert out["nodes"] == {"router": (300.0, 150.0)} and out["edges"] == []


def test_every_node_and_edge_exists():
    out = layout_topology(topo(3, 2), 600, 300)
    assert len(out["nodes"]) == 1 + 2 + 5
    assert len(out["edges"]) == 2 + 5
    for a, b in out["edges"]:
        assert a in out["nodes"] and b in out["nodes"]


@pytest.mark.parametrize("sizes", [(1,), (1, 1, 1), (5, 0, 12), (40,), (60, 30, 10)])
@pytest.mark.parametrize("size", [(520, 260), (900, 400), (300, 200)])
def test_all_nodes_stay_inside_the_canvas(sizes, size):
    w, h = size
    out = layout_topology(topo(*sizes), w, h)
    for x, y in out["nodes"].values():
        assert 0 <= x <= w and 0 <= y <= h


def test_nodes_do_not_share_a_position():
    out = layout_topology(topo(6, 4, 2), 800, 400)
    pts = [(round(x), round(y)) for x, y in out["nodes"].values()]
    assert len(set(pts)) == len(pts)


def test_ports_are_between_router_and_devices():
    out = layout_topology(topo(3), 800, 400)
    cx, cy = out["nodes"]["router"]
    dist = lambda k: ((out["nodes"][k][0] - cx) ** 2 + (out["nodes"][k][1] - cy) ** 2) ** 0.5
    assert dist("port:p0") < dist("dev:p0d0")


def test_port_with_no_devices_still_gets_a_node():
    out = layout_topology(topo(0, 2), 600, 300)
    assert "port:p0" in out["nodes"]


def test_radius_shrinks_with_many_devices_but_has_limits():
    assert node_radius(2, 800, 400) == 24
    assert node_radius(200, 800, 400) == 10
    assert node_radius(20, 800, 400) < node_radius(5, 800, 400)


def test_tiny_canvas_does_not_crash():
    out = layout_topology(topo(3, 3), 50, 50)
    assert len(out["nodes"]) == 9
