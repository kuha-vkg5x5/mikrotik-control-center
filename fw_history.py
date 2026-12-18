"""Історія знімків лічильників Firewall у JSON-файлі (окремий файл для кожного роутера)."""
import json
import os
import re

MIN_INTERVAL = 30           # секунд між збереженими знімками
MAX_AGE = 7 * 86400         # зберігаємо тиждень
MAX_POINTS = 20000


def history_path(router_name, folder=None):
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", str(router_name or "router")).strip("_") or "router"
    if folder is None:
        from app_paths import data_dir
        folder = data_dir()
    return os.path.join(folder, f"fw_history_{safe}.json")


def load_history(path):
    """Знімки з файлу; якщо файлу немає чи він пошкоджений — []."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        samples = data.get("samples") if isinstance(data, dict) else None
        if not isinstance(samples, list):
            return []
        return [s for s in samples if isinstance(s, dict) and isinstance(s.get("t"), (int, float))]
    except (OSError, ValueError):
        return []


def save_history(path, samples):
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"samples": samples}, f)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def should_store(samples, now, min_interval=MIN_INTERVAL):
    return not samples or now - samples[-1]["t"] >= min_interval


def add_sample(samples, sample, now=None, max_age=MAX_AGE, max_points=MAX_POINTS):
    """Додає знімок, відкидає застарілі й надлишкові. Повертає новий список (вхідний не змінює)."""
    now = sample["t"] if now is None else now
    result = [s for s in samples if now - s["t"] <= max_age] + [sample]
    return result[-max_points:]


def clear_history(path):
    try:
        os.remove(path)
        return True
    except FileNotFoundError:
        return True
    except OSError:
        return False


def baseline_path(router_name, folder=None):
    """Файл зі списком порушників на момент «Скинути лічильники» (окремий для кожного роутера)."""
    return history_path(router_name, folder).replace("fw_history_", "fw_ips_baseline_")


def load_baseline(path):
    """Набір «список|адреса» або None, якщо скидання ще не було."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        keys = data.get("keys") if isinstance(data, dict) else None
        return set(map(str, keys)) if isinstance(keys, list) else None
    except (OSError, ValueError):
        return None


def save_baseline(path, keys):
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"keys": sorted(keys)}, f)
        os.replace(tmp, path)
        return True
    except OSError:
        return False
