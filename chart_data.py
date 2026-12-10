"""Підготовка даних для графіків у стилі «середнє + діапазон»: чиста логіка без віджетів."""
import time


def bucketize(values, buckets):
    """Ділить values на buckets груп і повертає список (мін, середнє, макс) для кожної групи.

    Якщо значень менше, ніж груп, кожне значення — окрема група. Порожній вхід дає [].
    """
    values = [float(v) for v in values]
    if not values or buckets <= 0:
        return []
    n = min(buckets, len(values))
    result = []
    for i in range(n):
        lo = i * len(values) // n
        hi = (i + 1) * len(values) // n
        chunk = values[lo:hi] or [values[min(lo, len(values) - 1)]]
        result.append((min(chunk), sum(chunk) / len(chunk), max(chunk)))
    return result


def average(values):
    values = [float(v) for v in values]
    return sum(values) / len(values) if values else None


def time_labels(timestamps, count=4):
    """Рівномірно вибирає count підписів часу (ГГ:ХХ:СС) з нижньою межею 1."""
    if not timestamps:
        return []
    count = max(1, min(count, len(timestamps)))
    if count == 1:
        idx = [0]
    else:
        idx = [round(i * (len(timestamps) - 1) / (count - 1)) for i in range(count)]
    return [(i, time.strftime("%H:%M:%S", time.localtime(timestamps[i]))) for i in idx]


def nice_ceiling(value, minimum=1.0):
    """Верхня межа осі: округлення вгору до «гарного» числа (1, 2, 5 × 10^n)."""
    value = max(float(value), minimum)
    magnitude = 1.0
    while magnitude * 10 <= value:
        magnitude *= 10
    while magnitude > value:
        magnitude /= 10
    for step in (1, 2, 5, 10):
        if step * magnitude >= value:
            return step * magnitude
    return 10 * magnitude


def format_value(value, unit):
    if value is None:
        return "-"
    text = f"{value:.0f}" if abs(value) >= 100 or float(value).is_integer() else f"{value:.1f}"
    return f"{text} {unit}".strip()
