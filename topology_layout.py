"""Розкладка вузлів топології на полотні: роутер у центрі, порти навколо, пристрої на зовнішньому колі."""
import math


def node_radius(total_devices, width, height):
    """Радіус вузла зменшується, коли пристроїв багато."""
    r = min(width, height) / (6 + 0.6 * total_devices)
    return int(max(10, min(24, r)))


def layout_topology(topology, width, height):
    """Повертає {'nodes': {id: (x, y)}, 'edges': [(id, id)], 'node_r': r}.

    id вузлів: 'router', 'port:<ім'я>', 'dev:<ключ>'.
    Усі точки гарантовано лежать у межах полотна.
    """
    cx, cy = width / 2, height / 2
    ports = topology["ports"]
    total = sum(len(p["devices"]) for p in ports)
    r = node_radius(total, width, height)

    nodes = {"router": (cx, cy)}
    edges = []
    if not ports:
        return {"nodes": nodes, "edges": edges, "node_r": r}

    # місце під підписи: праворуч-ліворуч і знизу від вузла
    rx_dev = max(width / 2 - (r + 48), 10)
    ry_dev = max(height / 2 - (r + 30), 10)
    rx_port = rx_dev * 0.50
    # порти не повинні торкатися роутера (його радіус ~1.35 r плюс підпис), але лишаються всередині кола пристроїв
    ry_port = min(max(ry_dev * 0.58, r * 1.9 + 28), ry_dev * 0.8)

    weights = [max(1, len(p["devices"])) for p in ports]
    full = 2 * math.pi
    start = -math.pi / 2
    for port, weight in zip(ports, weights):
        span = full * weight / sum(weights)
        mid = start + span / 2
        port_id = f"port:{port['name']}"
        nodes[port_id] = (cx + rx_port * math.cos(mid), cy + ry_port * math.sin(mid))
        edges.append(("router", port_id))

        count = len(port["devices"])
        # якщо сусіди на дузі надто близько, чергуємо радіус
        arc_gap = (span / max(count, 1)) * (rx_dev + ry_dev) / 2
        stagger = count > 1 and arc_gap < 2.6 * r
        for j, dev in enumerate(port["devices"]):
            angle = start + span * (j + 0.5) / count
            scale = 0.80 if (stagger and j % 2) else 1.0
            dev_id = f"dev:{dev['key']}"
            nodes[dev_id] = (cx + rx_dev * scale * math.cos(angle), cy + ry_dev * scale * math.sin(angle))
            edges.append((port_id, dev_id))
        start += span
    return {"nodes": nodes, "edges": edges, "node_r": r}
