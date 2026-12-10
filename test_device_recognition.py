import pytest

from device_recognition import TYPES, classify_device

TABLE = {"3C0754": "Apple", "4C5E0C": "MikroTik", "DCA632": "Raspberry Pi Trading",
         "B4E62D": "Espressif", "001B63": "Apple", "2C3AE8": "Espressif",
         "A0B0C0": "Canon", "00D861": "Micro-Star INTL", "F0EE10": "Samsung Electronics"}


def kind(hostname="", mac="00:00:00:00:00:00", **kw):
    return classify_device(hostname, mac, oui_table=TABLE, **kw)["type"]


@pytest.mark.parametrize("hostname,expected", [
    ("iPhone-Olga", "phone"),
    ("Galaxy-S23", "phone"),
    ("android-1a2b3c4d", "phone"),
    ("DESKTOP-7K2L9QA", "computer"),
    ("MacBook-Pro", "computer"),
    ("LAPTOP-ABC", "computer"),
    ("Samsung-TV", "tv"),
    ("living-room-tv", "tv"),
    ("LGwebOSTV", "tv"),
    ("HP-LaserJet-1020", "printer"),
    ("NPI1A2B3C", "printer"),
    ("ipcam-garage", "camera"),
    ("esp32-sensor", "iot"),
    ("Shelly1-AABBCC", "iot"),
    ("raspberrypi", "sbc"),
    ("PS5-Dima", "console"),
    ("Xbox", "console"),
])
def test_hostname_recognition(hostname, expected):
    assert kind(hostname) == expected


@pytest.mark.parametrize("hostname", ["stvol", "tvoy-pc-name-x", "pickup", "campus"])
def test_short_words_inside_other_words_do_not_match(hostname):
    """'tv', 'pc', 'cam' не повинні спрацьовувати всередині чужих слів."""
    result = kind(hostname)
    assert result not in ("tv", "camera")


@pytest.mark.parametrize("mac,expected", [
    ("4C:5E:0C:00:00:01", "network"),
    ("DC:A6:32:00:00:01", "sbc"),
    ("B4:E6:2D:00:00:01", "iot"),
    ("A0:B0:C0:00:00:01", "printer"),
])
def test_strong_vendor_recognition(mac, expected):
    assert kind("", mac) == expected


def test_weak_vendor_gives_medium_confidence():
    r = classify_device("", "3C:07:54:00:00:01", oui_table=TABLE)
    assert (r["type"], r["confidence"]) == ("phone", "medium")


def test_hostname_wins_over_weak_vendor():
    # Apple за виробником це «телефон», але ім'я каже, що це ноутбук
    assert kind("MacBook-Air", "3C:07:54:00:00:01") == "computer"


def test_strong_vendor_wins_over_missing_hostname_but_not_vice_versa():
    # ім'я принтера важливіше за виробника-ПК
    assert kind("HP-LaserJet", "00:D8:61:00:00:01") == "printer"


def test_private_mac_without_other_hints_is_guessed_as_phone():
    r = classify_device("", "DA:A1:19:00:00:01", oui_table=TABLE)
    assert r["type"] == "phone" and r["confidence"] == "low"
    assert r["private_mac"] is True
    assert r["vendor"] == "Приватний MAC"


def test_nothing_known_gives_unknown():
    r = classify_device("", "00:11:22:33:44:55", oui_table=TABLE)
    assert r["type"] == "unknown" and r["vendor"] == "-"


def test_placeholder_hostname_is_ignored():
    assert kind("(без імені)", "00:11:22:33:44:55") == "unknown"


def test_none_values_do_not_crash():
    r = classify_device(None, None, oui_table=TABLE)
    assert r["type"] == "unknown"


def test_result_has_label_and_short_code_for_every_type():
    for key, (label, short) in TYPES.items():
        assert label and short


def test_explicit_vendor_overrides_lookup():
    r = classify_device("", "00:11:22:33:44:55", vendor="MikroTik", oui_table=TABLE)
    assert r["type"] == "network"


@pytest.mark.parametrize("hostname", ["twinkle", "darwin", "echoserver"])
def test_words_containing_win_or_echo_are_not_misclassified(hostname):
    assert kind(hostname) not in ("computer", "iot")


def test_windows_default_name_is_computer():
    assert kind("WIN-ABC123") == "computer"


def test_generic_shenzhen_vendor_is_not_automatically_iot():
    r = classify_device("", "00:11:22:33:44:55", vendor="Shenzhen Some Electronics", oui_table=TABLE)
    assert r["type"] == "unknown"
