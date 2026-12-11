import json

from topology_pos import (apply_manual, clamp_point, load_positions, pos_path, save_positions, to_fraction)


def test_clamp_keeps_point_inside_with_margin():
    assert clamp_point(-50, 9999, 400, 300, margin=20) == (20, 280)
    assert clamp_point(200, 150, 400, 300, margin=20) == (200, 150)


def test_clamp_on_tiny_canvas_gives_center():
    assert clamp_point(5, 5, 30, 30, margin=26) == (15.0, 15.0)


def test_fraction_roundtrip_and_bounds():
    fx, fy = to_fraction(100, 75, 400, 300)
    assert (fx, fy) == (0.25, 0.25)
    assert to_fraction(-10, 999, 400, 300) == (0.0, 1.0)
    assert to_fraction(10, 10, 0, 0) == (0.5, 0.5)


def test_apply_manual_overrides_only_known_nodes():
    nodes = {"router": (200, 150), "dev:a": (10, 10)}
    out = apply_manual(nodes, {"dev:a": (0.5, 0.5), "dev:gone": (0.1, 0.1)}, 400, 300)
    assert out["router"] == (200, 150)
    assert out["dev:a"] == (200.0, 150.0)
    assert "dev:gone" not in out
    assert nodes["dev:a"] == (10, 10)                      # вхідний словник не змінюється


def test_apply_manual_follows_window_size():
    out_small = apply_manual({"x": (0, 0)}, {"x": (0.5, 0.25)}, 400, 200)
    out_big = apply_manual({"x": (0, 0)}, {"x": (0.5, 0.25)}, 800, 400)
    assert out_small["x"] == (200.0, 50.0) and out_big["x"] == (400.0, 100.0)


def test_save_and_load_roundtrip(tmp_path):
    p = tmp_path / "t.json"
    save_positions(str(p), {"router": (0.5, 0.4), "dev:a": (0.1, 0.9)})
    assert load_positions(str(p)) == {"router": (0.5, 0.4), "dev:a": (0.1, 0.9)}


def test_load_ignores_garbage(tmp_path):
    p = tmp_path / "t.json"
    p.write_text("не json", encoding="utf-8")
    assert load_positions(str(p)) == {}
    p.write_text(json.dumps({"nodes": {"ok": [2, -1], "bad": [1], "txt": ["a", "b"], "t": [True, 0.5]}}), encoding="utf-8")
    assert load_positions(str(p)) == {"ok": (1.0, 0.0)}
    assert load_positions(str(tmp_path / "немає.json")) == {}


def test_pos_path_is_safe(tmp_path):
    p = pos_path("MikroTik/GW:1", folder=str(tmp_path))
    assert p.endswith("topology_MikroTik_GW_1.json") and p.startswith(str(tmp_path))
    assert pos_path("", folder=str(tmp_path)).endswith("topology_router.json")
