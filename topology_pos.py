"""Ручне розташування вузлів топології: чиста логіка (без вікон) + збереження у файл.

Позиції зберігаються як частки полотна (0..1), тому не залежать від розміру вікна.
"""
import json
import os
import re

MARGIN = 26          # мінімальний відступ вузла від краю полотна, пікселів


def pos_path(router_name, folder=None):
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", str(router_name or "router")).strip("_") or "router"
    if folder is None:
        from app_paths import data_dir
        folder = data_dir()
    return os.path.join(folder, f"topology_{safe}.json")


def clamp_point(x, y, width, height, margin=MARGIN):
    """Тримає точку всередині полотна (з відступом); на дуже малому полотні — у центрі."""
    lo_x, hi_x = margin, width - margin
    lo_y, hi_y = margin, height - margin
    cx = (lo_x + hi_x) / 2 if lo_x > hi_x else min(max(x, lo_x), hi_x)
    cy = (lo_y + hi_y) / 2 if lo_y > hi_y else min(max(y, lo_y), hi_y)
    return cx, cy


def to_fraction(x, y, width, height):
    """Піксельна точка -> частки полотна (обмежені 0..1)."""
    if width <= 0 or height <= 0:
        return 0.5, 0.5
    return min(max(x / width, 0.0), 1.0), min(max(y / height, 0.0), 1.0)


def apply_manual(nodes, manual, width, height, margin=MARGIN):
    """Накладає ручні позиції на авторозкладку; вузли без запису лишаються на місці."""
    out = dict(nodes)
    for node_id, frac in (manual or {}).items():
        if node_id in out:
            out[node_id] = clamp_point(frac[0] * width, frac[1] * height, width, height, margin)
    return out


def _clean(raw):
    out = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            if (isinstance(k, str) and isinstance(v, (list, tuple)) and len(v) == 2
                    and all(isinstance(n, (int, float)) and not isinstance(n, bool) for n in v)):
                out[k] = (min(max(float(v[0]), 0.0), 1.0), min(max(float(v[1]), 0.0), 1.0))
    return out


def load_positions(path):
    """{id: (частка_x, частка_y)}; відсутній або пошкоджений файл -> порожній словник."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return _clean(data.get("nodes") if isinstance(data, dict) else None)
    except (OSError, ValueError):
        return {}


def save_positions(path, manual):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"nodes": {k: [round(v[0], 5), round(v[1], 5)] for k, v in manual.items()}}, f, ensure_ascii=False)
    os.replace(tmp, path)
