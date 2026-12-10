"""Де програма зберігає свої дані (налаштування, пароль входу, історія, резервні копії).

Програма, встановлена в Program Files, не може писати у власну папку, тому всі
файли користувача лежать у %APPDATA%\\MikroTikControlCenter (на Windows).
Змінна середовища MTCC_DATA_DIR дозволяє вказати іншу папку (зручно для тестів).
"""
import glob
import os
import shutil

APP_DIR_NAME = "MikroTikControlCenter"
ENV_OVERRIDE = "MTCC_DATA_DIR"

# Файли, які раніше лежали поруч із програмою (у поточній папці)
LEGACY_FILES = ("settings.json", "app_lock.json")
LEGACY_PATTERNS = ("fw_history_*.json",)
LEGACY_DIRS = ("backups",)


def data_dir():
    """Папка даних програми (створюється, якщо її немає)."""
    custom = os.environ.get(ENV_OVERRIDE)
    if custom:
        path = custom
    elif os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        path = os.path.join(base, APP_DIR_NAME)
    else:
        path = os.path.join(os.path.expanduser("~"), ".mikrotik-control-center")
    os.makedirs(path, exist_ok=True)
    return path


def data_path(name):
    """Повний шлях до файлу чи папки всередині папки даних."""
    return os.path.join(data_dir(), name)


def migrate_legacy(old_dir=".", new_dir=None):
    """Одноразово копіює старі файли з old_dir у папку даних (існуючі не перезаписує).

    Повертає список скопійованих імен. Помилки копіювання не зупиняють програму.
    """
    new_dir = new_dir or data_dir()
    if os.path.abspath(old_dir) == os.path.abspath(new_dir):
        return []
    moved = []
    names = list(LEGACY_FILES)
    for pattern in LEGACY_PATTERNS:
        names += [os.path.basename(p) for p in glob.glob(os.path.join(old_dir, pattern))]
    for name in names:
        src, dst = os.path.join(old_dir, name), os.path.join(new_dir, name)
        if os.path.isfile(src) and not os.path.exists(dst):
            try:
                shutil.copy2(src, dst)
                moved.append(name)
            except OSError:
                pass
    for name in LEGACY_DIRS:
        src, dst = os.path.join(old_dir, name), os.path.join(new_dir, name)
        if os.path.isdir(src) and not os.path.exists(dst):
            try:
                shutil.copytree(src, dst)
                moved.append(name)
            except OSError:
                pass
    return moved
