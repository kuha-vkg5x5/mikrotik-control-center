"""Текстова таблиця з колонками, ширина яких підбирається за вмістом (довгі значення більше не зсувають стовпці)."""


def format_table(headers, rows, right=(), sep=" | "):
    """headers — список підписів; rows — список рядків (списки значень); right — індекси колонок із вирівнюванням праворуч.

    Остання колонка не добивається пробілами (це коментар довільної довжини). Повертає (список рядків тексту)."""
    cells = [[str(c) for c in row] for row in rows]
    widths = [len(h) for h in headers]
    for row in cells:
        for i, value in enumerate(row[:len(widths)]):
            widths[i] = max(widths[i], len(value))
    last = len(headers) - 1

    def fmt(row):
        parts = []
        for i, value in enumerate(row[:len(headers)]):
            if i == last:
                parts.append(value)
            else:
                parts.append(value.rjust(widths[i]) if i in right else value.ljust(widths[i]))
        return sep.join(parts)

    head = fmt(headers)
    return [head, "-" * max(len(head), max((len(fmt(r)) for r in cells), default=0))] + [fmt(r) for r in cells]
