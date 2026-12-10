import time

import pytest

from core_mikrotik import build_backup_name

NOW = time.strptime("2026-01-02 03:04:05", "%Y-%m-%d %H:%M:%S")


def test_empty_name_gives_default_with_host_and_time():
    assert build_backup_name("192.168.1.1", "", True, NOW) == "mt_192.168.1.1_20260102_030405"


def test_none_name_gives_default():
    assert build_backup_name("r1", None, True, NOW) == "mt_r1_20260102_030405"


def test_custom_name_with_timestamp():
    assert build_backup_name("r1", "office", True, NOW) == "office_20260102_030405"


def test_custom_name_without_timestamp_is_exact():
    assert build_backup_name("r1", "office", False, NOW) == "office"


def test_spaces_around_name_are_trimmed():
    assert build_backup_name("r1", "  office  ", False, NOW) == "office"


def test_name_of_maximum_length_is_accepted():
    name = "a" * 50
    assert build_backup_name("r1", name, False, NOW) == name


@pytest.mark.parametrize("bad", [
    "a" * 51,            # задовга
    "my backup",         # пробіл
    "офіс",              # кирилиця
    "name;reboot",       # спроба дописати команду роутеру
    "name=1 comment=x",  # зайві параметри команди
    "../etc",            # шлях замість назви
    "a/b",
    'a"b',
])
def test_unsafe_or_invalid_names_are_rejected(bad):
    with pytest.raises(ValueError):
        build_backup_name("r1", bad, True, NOW)
