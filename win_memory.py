"""Запам'ятовування розміру вікна-діалогу: підключається одним викликом track(win, memory, key)."""


def track(win, memory, key, delay_ms=500):
    """Після кожної зміни розміру (із затримкою) записує його в memory (SizeMemory)."""
    if memory is None:
        return
    job = {"id": None}

    def save():
        job["id"] = None
        try:
            if win.winfo_exists():
                memory.set(key, win.winfo_width(), win.winfo_height())
        except Exception:
            pass

    def on_configure(event):
        if event.widget is not win:
            return
        if job["id"] is not None:
            try:
                win.after_cancel(job["id"])
            except Exception:
                pass
        job["id"] = win.after(delay_ms, save)

    win.bind("<Configure>", on_configure, add="+")


def start_size(win, memory, key, default):
    """(w, h) для відкриття вікна: збережений розмір (не більший за екран) або default."""
    if memory is None:
        return default
    try:
        limit = (win.winfo_screenwidth(), win.winfo_screenheight())
    except Exception:
        limit = None
    return memory.get(key, default, limit)
