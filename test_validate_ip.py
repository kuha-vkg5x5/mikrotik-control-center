import pytest

from core_mikrotik import validate_ip


# --- Основний сценарій ---

def test_valid_ipv4_is_returned_unchanged():
    assert validate_ip("192.168.1.5") == "192.168.1.5"


# --- Граничні випадки: коректні значення ---

def test_spaces_around_ip_are_trimmed():
    assert validate_ip("  10.0.0.1  ") == "10.0.0.1"


def test_lowest_and_highest_ipv4():
    assert validate_ip("0.0.0.0") == "0.0.0.0"
    assert validate_ip("255.255.255.255") == "255.255.255.255"


def test_ipv6_is_accepted():
    assert validate_ip("::1") == "::1"


# --- Граничні випадки: некоректні значення ---

@pytest.mark.parametrize("bad_value", [
    "abc",               # не адреса
    "",                  # порожній рядок
    "   ",               # самі пробіли
    "999.1.1.1",         # октет більше 255
    "256.0.0.1",         # межа: 255 ще можна, 256 вже ні
    "192.168.1",         # замало октетів
    "192.168.1.1.1",     # забагато октетів
    "192.168.1.5/24",    # це мережа, а не адреса
    "192.168.1.-1",      # від'ємне число
])
def test_invalid_ip_raises_value_error(bad_value):
    with pytest.raises(ValueError):
        validate_ip(bad_value)


def test_error_message_contains_bad_value():
    with pytest.raises(ValueError, match="abc"):
        validate_ip("abc")
