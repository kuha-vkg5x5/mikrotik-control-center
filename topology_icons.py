"""Значки вузлів топології, намальовані на tk.Canvas (без картинок): ноутбук, сервер, глобус на цегляній стіні тощо.

Кожен значок малюється в умовному квадраті -20..20 і масштабується під розмір half (пів-розміру в пікселях).
Офлайн-пристрої малюються «вицвілими» (кольори змішуються з кольором тла).
"""
from ui_theme import mix

KINDS = ("router", "switch", "wifi", "computer", "phone", "tv", "printer", "camera", "iot",
         "console", "sbc", "vm", "network", "unknown")

# тип пристрою з device_recognition -> тип значка
DEVICE_ICON = {"computer": "computer", "phone": "phone", "tv": "tv", "printer": "printer", "camera": "camera",
               "iot": "iot", "console": "console", "sbc": "sbc", "vm": "vm", "network": "network"}

SCREEN = "#3FA2F7"
SCREEN_HI = "#8FD0FF"
LAND = "#5CC36B"
DARK = "#26324A"
DARK2 = "#3A4A68"
METAL = "#CBD5E3"
METAL_D = "#8FA0B8"
BRICK = "#C8512B"
BRICK_D = "#9E3B1D"
MORTAR = "#E9D8C8"
GLOBE = "#2F8FE6"
YELLOW = "#F7C948"
GREEN = "#2ECC71"
PCB = "#2E8B57"


def icon_kind_for_device(device):
    return DEVICE_ICON.get((device or {}).get("type"), "unknown")


def icon_kind_for_port(port_kind):
    return "wifi" if port_kind == "wifi" else "switch"


def draw_node_icon(canvas, kind, x, y, half, bg, dim=False, tag="node"):
    """Малює значок типу kind з центром (x, y). Невідомий тип -> «unknown»."""
    u = half / 20.0
    ow = max(1, int(round(u * 1.1)))

    def C(color):
        return mix(color, bg, 0.62) if dim else color

    def P(*pts):
        return [x + v * u if i % 2 == 0 else y + v * u for i, v in enumerate(pts)]

    def rect(x1, y1, x2, y2, fill, outline=None, w=None):
        canvas.create_rectangle(*P(x1, y1, x2, y2), fill=C(fill), outline=C(outline or DARK) if outline != "" else "",
                                width=w or ow, tags=tag)

    def oval(x1, y1, x2, y2, fill, outline=None, w=None):
        canvas.create_oval(*P(x1, y1, x2, y2), fill=C(fill), outline=C(outline or DARK) if outline != "" else "",
                           width=w or ow, tags=tag)

    def poly(*pts, fill, outline=None):
        canvas.create_polygon(*P(*pts), fill=C(fill), outline=C(outline or DARK), width=ow, joinstyle="round", tags=tag)

    def line(*pts, color=DARK, w=None):
        canvas.create_line(*P(*pts), fill=C(color), width=w or ow, capstyle="round", joinstyle="round", tags=tag)

    def arc(x1, y1, x2, y2, start, extent, color, w):
        canvas.create_arc(*P(x1, y1, x2, y2), start=start, extent=extent, style="arc", outline=C(color), width=w, tags=tag)

    def screen(x1, y1, x2, y2):
        """Синій екран зі світлими «материками», як на зразку."""
        rect(x1, y1, x2, y2, SCREEN, outline="")
        w, h = x2 - x1, y2 - y1
        oval(x1 + w * 0.12, y1 + h * 0.18, x1 + w * 0.42, y1 + h * 0.62, LAND, outline="")
        oval(x1 + w * 0.5, y1 + h * 0.35, x1 + w * 0.88, y1 + h * 0.82, LAND, outline="")
        line(x1 + 1, y1 + 1.5, x2 - 1, y1 + 1.5, color=SCREEN_HI, w=max(1, ow - 1))

    if kind == "router":                                  # глобус перед цегляною стіною (як у зразку)
        rect(-20, -17, 20, 5, BRICK, outline=BRICK_D)
        for yy in (-9.7, -2.3):
            line(-20, yy, 20, yy, color=MORTAR, w=max(1, ow - 1))
        for yy, shift in ((-17, 0), (-9.7, 6), (-2.3, 0)):
            for xx in range(-14 + shift, 20, 12):
                line(xx, yy, xx, yy + 7.4, color=MORTAR, w=max(1, ow - 1))
        oval(-13, -8, 13, 18, GLOBE, outline=DARK)
        canvas.create_oval(*P(-6, -8, 6, 18), outline=C(SCREEN_HI), width=max(1, ow - 1), tags=tag)
        line(-12.6, 5, 12.6, 5, color=SCREEN_HI, w=max(1, ow - 1))
        line(-10, -1.5, 10, -1.5, color=SCREEN_HI, w=max(1, ow - 1))
        line(-10, 11.5, 10, 11.5, color=SCREEN_HI, w=max(1, ow - 1))
        oval(-9, -2, -2, 6, LAND, outline="")
        oval(2, 6, 9, 14, LAND, outline="")
    elif kind == "switch":                                # комутатор: плаский корпус із портами
        rect(-19, -7, 19, 9, DARK2, outline=DARK)
        rect(-19, -7, 19, -3, DARK, outline="")
        for i in range(6):
            xx = -15 + i * 6
            rect(xx, 0, xx + 3.5, 5, METAL, outline=DARK, w=1)
        oval(14, -6, 17, -3, GREEN, outline="")
    elif kind == "wifi":                                  # точка доступу: крапка й дуги
        oval(-16, -16, 16, 16, DARK2, outline=DARK)
        oval(-2.2, 5, 2.2, 9.4, "#FFB454", outline="")
        for r_ in (6, 11, 16):
            arc(-r_, 7 - r_, r_, 7 + r_, 50, 80, "#FFB454", max(1, ow + 1))
    elif kind == "computer":                              # ноутбук
        rect(-16, -15, 16, 5, DARK, outline=DARK)
        screen(-13, -12, 13, 2.5)
        poly(-20, 8, 20, 8, 15, 14, -15, 14, fill=METAL, outline=METAL_D)
        line(-6, 11, 6, 11, color=METAL_D, w=max(1, ow - 1))
    elif kind == "phone":
        rect(-8, -17, 8, 17, DARK, outline=DARK)
        screen(-6, -13, 6, 11)
        oval(-1.3, 12.6, 1.3, 15.2, DARK2, outline="")
    elif kind == "tv":
        rect(-19, -14, 19, 8, DARK, outline=DARK)
        screen(-16.5, -11.5, 16.5, 5.5)
        poly(-5, 8, 5, 8, 8, 14, -8, 14, fill=METAL, outline=METAL_D)
    elif kind == "printer":
        rect(-9, -15, 9, -3, "#FFFFFF", outline=METAL_D)
        rect(-18, -4, 18, 9, METAL, outline=METAL_D)
        rect(-18, -4, 18, -1, METAL_D, outline="")
        rect(-10, 4, 10, 15, "#FFFFFF", outline=METAL_D)
        line(-6, 8, 6, 8, color=METAL_D, w=1)
        line(-6, 11, 3, 11, color=METAL_D, w=1)
        oval(12, 1, 15, 4, GREEN, outline="")
    elif kind == "camera":
        rect(-18, -9, 8, 5, METAL, outline=METAL_D)
        oval(2, -12, 18, 8, DARK, outline=DARK)
        oval(6, -8, 14, 4, SCREEN, outline="")
        oval(8.5, -5, 11, -1.5, SCREEN_HI, outline="")
        line(-5, 5, -5, 12, color=DARK, w=ow + 1)
        line(-12, 14, 2, 14, color=DARK, w=ow + 1)
    elif kind == "iot":                                   # розумна лампа
        oval(-11, -17, 11, 6, YELLOW, outline="#B98B0F")
        oval(-6, -13, -1, -8, "#FFF1B8", outline="")
        rect(-5, 6, 5, 11, METAL, outline=METAL_D)
        rect(-3.5, 11, 3.5, 15, DARK2, outline=DARK)
    elif kind == "console":                               # геймпад
        poly(-18, -4, -12, -10, 12, -10, 18, -4, 20, 8, 15, 11, 9, 6, -9, 6, -15, 11, -20, 8,
             fill=DARK2, outline=DARK)
        line(-12, -2, -12, 3, color="#FFFFFF", w=ow + 1)
        line(-14.5, 0.5, -9.5, 0.5, color="#FFFFFF", w=ow + 1)
        oval(8, -4, 11.5, -0.5, "#FF6B6B", outline="")
        oval(12.5, -1, 16, 2.5, "#4DABF7", outline="")
    elif kind == "sbc":                                   # плата
        rect(-19, -12, 19, 12, PCB, outline="#1B5E3B")
        rect(-6, -7, 6, 5, DARK, outline=DARK2)
        for i in range(4):
            line(-15 + i * 3, -9, -15 + i * 3, -6, color=YELLOW, w=1)
        rect(10, -10, 17, 0, METAL, outline=METAL_D, w=1)
        oval(-16, 5, -13, 8, YELLOW, outline="")
    elif kind in ("vm", "server"):                        # серверна вежа
        rect(-11, -17, 11, 17, DARK, outline=DARK)
        for i in range(4):
            yy = -14 + i * 7.5
            rect(-8, yy, 8, yy + 5.5, DARK2, outline="#5B6E92", w=1)
            oval(3.5, yy + 1.8, 6, yy + 4.3, GREEN if i != 2 else YELLOW, outline="")
            line(-6, yy + 2.8, 0, yy + 2.8, color="#7F92B5", w=1)
    elif kind == "network":                               # мережеве обладнання (AP / роутер)
        rect(-18, 0, 18, 11, DARK2, outline=DARK)
        for i in range(4):
            oval(-13 + i * 5, 4, -10 + i * 5, 7, GREEN, outline="")
        line(-12, 0, -15, -14, color=DARK, w=ow + 1)
        line(12, 0, 15, -14, color=DARK, w=ow + 1)
        arc(-6, -12, 6, 0, 30, 120, "#FFB454", max(1, ow))
    else:                                                 # unknown: монітор із «?»
        rect(-15, -14, 15, 8, DARK, outline=DARK)
        rect(-12.5, -11.5, 12.5, 5.5, "#516080", outline="")
        canvas.create_text(*P(0, -3), text="?", fill=C("#FFFFFF"), font=("Times New Roman", max(8, int(15 * u)), "bold"), tags=tag)
        poly(-5, 8, 5, 8, 8, 14, -8, 14, fill=METAL, outline=METAL_D)
