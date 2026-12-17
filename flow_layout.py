"""Адаптивні панелі кнопок: якщо елементи не вміщуються в один рядок, вони переносяться на наступний.

Використання: make_flow(frame) — після того, як усі дочірні віджети вже розставлені через pack(side=left/right).
Ліві елементи йдуть зліва направо, праві — притискаються до правого краю; коли місця не вистачає, рядок ділиться.
"""

def _pad(value):
    if isinstance(value, (tuple, list)):
        return (int(value[0]), int(value[-1]))
    return (int(value), int(value))


def plan_rows(items, width):
    """items: список (потрібна_ширина, ліворуч?) -> список рядків із індексами елементів. Чиста функція (її перевіряють тести)."""
    rows, row, used = [], [], 0
    for index, (need, _left) in enumerate(items):
        if row and used + need > width:
            rows.append(row)
            row, used = [], 0
        row.append(index)
        used += need
    if row:
        rows.append(row)
    return rows


class FlowLayout:
    def __init__(self, frame, items=None):
        self.frame = frame
        self.enabled = items is None
        self._items_fn = items
        self._items = self._snapshot() if items is None else []
        self._signature = None
        self._bound = set()
        self._idle = None
        if self.enabled:
            self._apply_grid()
        frame.bind("<Configure>", self._on_configure, add="+")
        self._watch_items()

    def _watch_items(self):
        """Змінився розмір елемента (шрифт, текст кнопки) — перераховуємо рядки."""
        for item in self._items:
            widget = item["widget"]
            if id(widget) not in self._bound:
                self._bound.add(id(widget))
                try:
                    widget.bind("<Configure>", self._schedule, add="+")
                except NotImplementedError:
                    pass            # CTkSegmentedButton не підтримує bind

    def _schedule(self, event=None):
        if self.enabled and self._idle is None:
            self._idle = self.frame.after(30, self._run_scheduled)

    def _run_scheduled(self):
        self._idle = None
        if self.enabled:
            self._apply_grid()

    # --- елементи ---
    def _snapshot(self):
        result = []
        for widget in self.frame.pack_slaves():
            info = widget.pack_info()
            result.append(dict(widget=widget, left=info.get("side", "left") != "right",
                               padx=_pad(info.get("padx", 0)), pady=_pad(info.get("pady", 0))))
        lefts = [i for i in result if i["left"]]
        rights = [i for i in result if not i["left"]][::-1]        # перший запакований справа — найправіший
        return lefts + rights

    def set_items(self, items):
        """Для панелей зі змінним складом: items — список (widget, left, padx, pady)."""
        self._items = [dict(widget=w, left=left, padx=_pad(px), pady=_pad(py)) for w, left, px, py in items]
        self._signature = None
        self._watch_items()
        if self.enabled:
            self._apply_grid()

    def enable(self):
        self.enabled = True
        self._signature = None
        self._apply_grid()

    def disable(self):
        for item in self._items:
            item["widget"].place_forget()
        self.enabled = False
        self._signature = None

    # --- розкладка ---
    def _on_configure(self, event=None):
        if self.enabled:
            self._apply_grid()

    def _scaling(self):
        """customtkinter сам множить координати place() і висоту на масштаб Windows (125 %, 150 %) — компенсуємо."""
        try:
            return float(self.frame._get_widget_scaling()) or 1.0
        except Exception:
            return 1.0

    def _apply_grid(self):
        if not self._items:
            return
        width = self.frame.winfo_width()
        if width < 50:
            width = 100000          # ще не намальовано: поки в один рядок
        needs = [(it["widget"].winfo_reqwidth() + it["padx"][0] + it["padx"][1], it["left"]) for it in self._items]
        rows = plan_rows(needs, width - 8)
        signature = (tuple(tuple(r) for r in rows), tuple(n for n, _ in needs), width)       # ширина важлива: від неї залежить притискання вправо
        if signature == self._signature:
            return
        self._signature = signature
        for widget in self.frame.pack_slaves():
            widget.pack_forget()           # pack і place в одному контейнері краще не змішувати
        scale = self._scaling()
        y = 2
        for row in rows:
            height = max(self._items[i]["widget"].winfo_reqheight() + sum(self._items[i]["pady"]) for i in row)
            lefts = [i for i in row if self._items[i]["left"]]
            rights = [i for i in row if not self._items[i]["left"]]
            x = 4
            for i in lefts:
                it = self._items[i]
                it["widget"].place(x=(x + it["padx"][0]) / scale, y=(y + (height - it["widget"].winfo_reqheight()) // 2) / scale)
                x += needs[i][0]
            x = max(x, width - 4 - sum(needs[i][0] for i in rights)) if width < 100000 else x
            for i in rights:
                it = self._items[i]
                it["widget"].place(x=(x + it["padx"][0]) / scale, y=(y + (height - it["widget"].winfo_reqheight()) // 2) / scale)
                x += needs[i][0]
            y += height
        try:
            self.frame.configure(height=(y + 2) / scale)
        except Exception:
            pass


def make_flow(frame):
    return FlowLayout(frame)
