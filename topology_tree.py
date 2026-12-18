"""Розкладка топології «інтелект-карта»: зліва роутер, далі порти, далі пристрої; з'єднання йдуть зліва направо.

Чиста логіка без вікон (її перевіряють тести). Розміри плиток передаються ззовні, бо залежать від шрифту.
"""

PAD_X = 22
PAD_Y = 22
GAP_X = 74            # відстань між колонками (місце для з'єднань і кнопки згортання)
ROW_H = 38            # крок між рядками пристроїв
GROUP_GAP = 16        # додатковий проміжок між групами портів
ROUTER_H, PORT_H, DEV_H = 44, 34, 30


def layout_tree(topology, width, height, widths, collapsed=(), scroll=0):
    """Повертає словник:
      nodes  {id: (x, y)}  — центри плиток;  sizes {id: (w, h)};
      edges  [(батько, дитина)];  groups {port_id: [id пристроїв]};
      content_h — повна висота вмісту;  scroll — прийнятий зсув (0..content_h-height).

    widths: {id: ширина плитки}. id: 'router', 'port:<ім'я>', 'dev:<ключ>'. collapsed — id портів, діти яких сховані.
    """
    ports = topology["ports"]
    router_w = widths.get("router", 120)
    port_w = max([widths.get(f"port:{p['name']}", 100) for p in ports] or [100])
    dev_w = max([widths.get(f"dev:{d['key']}", 100) for p in ports for d in p["devices"]] or [100])
    gap = GAP_X if width >= router_w + port_w + dev_w + 2 * GAP_X + 2 * PAD_X else 48
    x_router = PAD_X + router_w / 2
    x_port = PAD_X + router_w + gap + port_w / 2
    x_dev = PAD_X + router_w + gap + port_w + gap + dev_w / 2

    nodes, sizes, edges, groups = {}, {}, [], {}
    y = PAD_Y
    port_ys = []
    for port in ports:
        pid = f"port:{port['name']}"
        hidden = pid in collapsed or not port["devices"]
        if hidden:
            py = y + ROW_H / 2
            y += ROW_H
        else:
            first = y
            ids = []
            for dev in port["devices"]:
                did = f"dev:{dev['key']}"
                nodes[did] = (x_dev, y + ROW_H / 2)
                sizes[did] = (dev_w, DEV_H)
                edges.append((pid, did))
                ids.append(did)
                y += ROW_H
            py = (first + y) / 2
            groups[pid] = ids
        nodes[pid] = (x_port, py)
        sizes[pid] = (port_w, PORT_H)
        edges.append(("router", pid))
        port_ys.append(py)
        y += GROUP_GAP
    content_h = max(y - GROUP_GAP + PAD_Y + 16, 2 * PAD_Y + ROUTER_H + 16)       # знизу місце під легенду
    router_y = (port_ys[0] + port_ys[-1]) / 2 if port_ys else content_h / 2
    nodes["router"] = (x_router, router_y)
    sizes["router"] = (router_w, ROUTER_H)

    if content_h <= height:                       # вміст нижчий за полотно — центруємо по вертикалі
        shift, scroll = (height - content_h) / 2, 0
    else:
        scroll = max(0, min(int(scroll), int(content_h - height)))
        shift = -scroll
    nodes = {k: (x, yy + shift) for k, (x, yy) in nodes.items()}
    return {"nodes": nodes, "sizes": sizes, "edges": edges, "groups": groups, "content_h": content_h, "scroll": scroll}
