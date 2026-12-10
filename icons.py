"""Прості векторні іконки, що малюються на tk.Canvas (без картинок і залежності від шрифтів)."""

ICON_NAMES = ("monitor", "devices", "topology", "vpn", "firewall", "deploy", "rules", "backup", "gear")


def draw_icon(canvas, name, color, size=22, x=0, y=0, tag="icon"):
    """Малює іконку name у квадраті size×size з лівим верхнім кутом (x, y). Невідоме ім'я -> коло."""
    u = size / 24.0
    w = max(1.6, 2.0 * u)

    def P(*pts):
        return [v for i, p in enumerate(pts) for v in ((x + p * u) if i % 2 == 0 else (y + p * u),)]

    def line(*pts, **kw):
        canvas.create_line(*P(*pts), fill=color, width=w, capstyle="round", joinstyle="round", tags=tag, **kw)

    def oval(x1, y1, x2, y2, fill=""):
        canvas.create_oval(*P(x1, y1, x2, y2), outline=color, fill=fill, width=w, tags=tag)

    def rect(x1, y1, x2, y2):
        canvas.create_rectangle(*P(x1, y1, x2, y2), outline=color, width=w, tags=tag)

    if name == "monitor":                               # лінійний графік
        line(3, 20, 21, 20)
        line(3, 15, 9, 9, 13, 13, 21, 4)
    elif name == "devices":                             # екран на підставці
        rect(3, 4, 21, 16)
        line(9, 20, 15, 20)
        line(12, 16, 12, 20)
    elif name == "topology":                            # три вузли
        line(12, 7, 6, 17)
        line(12, 7, 18, 17)
        line(6, 17, 18, 17)
        oval(9, 3, 15, 9, fill=color)
        oval(3, 14, 9, 20, fill=color)
        oval(15, 14, 21, 20, fill=color)
    elif name == "vpn":                                 # замок
        rect(5, 11, 19, 21)
        canvas.create_arc(*P(7, 3, 17, 15), start=0, extent=180, style="arc", outline=color, width=w, tags=tag)
        line(12, 15, 12, 18)
    elif name == "firewall":                            # щит
        canvas.create_polygon(*P(12, 3, 20, 6, 20, 13, 12, 21, 4, 13, 4, 6), outline=color, fill="",
                              width=w, joinstyle="round", tags=tag)
        line(8.5, 12, 11, 14.5, 16, 9)
    elif name == "deploy":                              # стрілка вгору
        line(12, 17, 12, 5)
        line(6, 11, 12, 5, 18, 11)
        line(4, 21, 20, 21)
    elif name == "rules":                               # повзунки
        line(3, 6, 21, 6)
        line(3, 12, 21, 12)
        line(3, 18, 21, 18)
        oval(7, 3.5, 12, 8.5, fill=color)
        oval(14, 9.5, 19, 14.5, fill=color)
        oval(6, 15.5, 11, 20.5, fill=color)
    elif name == "backup":                              # база даних / диск
        oval(4, 3, 20, 9)
        line(4, 6, 4, 18)
        line(20, 6, 20, 18)
        canvas.create_arc(*P(4, 15, 20, 21), start=180, extent=180, style="arc", outline=color, width=w, tags=tag)
        canvas.create_arc(*P(4, 9, 20, 15), start=180, extent=180, style="arc", outline=color, width=w, tags=tag)
    elif name == "gear":                                # шестерня: коло зі «зубцями»
        import math
        cx, cy = 12, 12
        for k in range(8):
            a = math.radians(k * 45)
            line(cx + 7 * math.cos(a), cy + 7 * math.sin(a), cx + 10 * math.cos(a), cy + 10 * math.sin(a))
        oval(6, 6, 18, 18)
        oval(10, 10, 14, 14)
    else:
        oval(4, 4, 20, 20)
