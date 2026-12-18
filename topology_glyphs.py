"""Лінійні значки пристроїв для топології: той самий стиль, що й іконки меню (тонка обводка, закруглені кінці)."""

GLYPHS = ("router", "switch", "wifi", "computer", "phone", "tv", "printer", "camera", "iot",
          "console", "sbc", "vm", "network", "unknown")


def draw_glyph(canvas, kind, cx, cy, size, color, tag="glyph"):
    """Малює значок kind у квадраті size×size із центром (cx, cy)."""
    u = size / 24.0
    x0, y0 = cx - size / 2, cy - size / 2
    w = max(1.5, 1.9 * u)

    def P(*pts):
        return [x0 + p * u if i % 2 == 0 else y0 + p * u for i, p in enumerate(pts)]

    def line(*pts):
        canvas.create_line(*P(*pts), fill=color, width=w, capstyle="round", joinstyle="round", tags=tag)

    def rect(a, b, c, d):
        canvas.create_rectangle(*P(a, b, c, d), outline=color, width=w, tags=tag)

    def oval(a, b, c, d, fill=""):
        canvas.create_oval(*P(a, b, c, d), outline=color if not fill else "", fill=fill, width=w, tags=tag)

    def arc(a, b, c, d, start, extent):
        canvas.create_arc(*P(a, b, c, d), start=start, extent=extent, style="arc", outline=color, width=w, tags=tag)

    if kind == "router":
        rect(3, 13, 21, 20)
        line(7, 16.5, 7.1, 16.5)
        line(11, 16.5, 11.1, 16.5)
        line(7, 13, 5, 6)
        line(17, 13, 19, 6)
    elif kind == "switch":
        rect(2, 8, 22, 17)
        for px in (6, 10, 14, 18):
            line(px, 11, px, 14)
    elif kind == "wifi":
        arc(2, 5, 22, 25, 50, 80)
        arc(6, 9, 18, 21, 45, 90)
        oval(11, 17, 13, 19, fill=color)
    elif kind == "computer":
        rect(3, 4, 21, 16)
        line(9, 20, 15, 20)
        line(12, 16, 12, 20)
    elif kind == "phone":
        rect(7, 2, 17, 22)
        line(11, 19, 13, 19)
    elif kind == "tv":
        rect(3, 7, 21, 20)
        line(8, 2, 12, 7, 16, 2)
    elif kind == "printer":
        rect(3, 9, 21, 18)
        rect(7, 3, 17, 9)
        rect(7, 14, 17, 21)
    elif kind == "camera":
        rect(2, 7, 22, 19)
        oval(8, 9, 16, 17)
        line(7, 4, 10, 7)
    elif kind == "iot":
        rect(7, 7, 17, 17)
        for p in (9.5, 14.5):
            line(p, 3, p, 7)
            line(p, 17, p, 21)
            line(3, p, 7, p)
            line(17, p, 21, p)
    elif kind == "console":
        canvas.create_polygon(*P(4, 8, 20, 8, 22, 16, 19, 18, 15, 14, 9, 14, 5, 18, 2, 16), outline=color, fill="",
                              width=w, joinstyle="round", tags=tag)
        line(7, 10.5, 7, 12.5)
        line(6, 11.5, 8, 11.5)
    elif kind == "sbc":
        rect(3, 5, 21, 19)
        rect(7, 9, 13, 15)
        line(16, 9, 18, 9)
        line(16, 12, 18, 12)
        line(16, 15, 18, 15)
    elif kind == "vm":
        rect(3, 8, 16, 21)
        line(3, 8, 8, 3, 21, 3, 21, 16, 16, 21)
        line(16, 8, 21, 3)
    elif kind == "network":
        oval(9, 2, 15, 8)
        oval(2, 16, 8, 22)
        oval(16, 16, 22, 22)
        line(12, 8, 12, 12, 5, 12, 5, 16)
        line(12, 12, 19, 12, 19, 16)
    else:
        canvas.create_text(cx, cy, text="?", fill=color, font=("Arial", max(8, int(size * 0.8)), "bold"), tags=tag)
